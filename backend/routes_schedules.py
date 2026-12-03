import asyncio
import hmac
import os
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel

from core import clean, db, iso, log, new_id, notify, now, uid
from hub import hub
from runner import start_run

router = APIRouter(prefix="/api")
GRACE = timedelta(minutes=10)
DAY_NAMES = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


class ScheduleIn(BaseModel):
    name: str = ""
    skill_id: str
    device_id: str
    variables: dict = {}
    kind: str = "weekly"  # weekly | daily | once
    days: list[int] = [0]  # 0 = lunes
    time: str = "09:00"
    date: str | None = None
    tz: str = "Europe/Madrid"
    enabled: bool = True


def compute_next(s: dict, after: datetime) -> str | None:
    tz = ZoneInfo(s.get("tz") or "UTC")
    hh, mm = (int(x) for x in s.get("time", "09:00").split(":"))
    local_after = after.astimezone(tz)
    if s.get("kind") == "once":
        if not s.get("date"):
            return None
        y, m, d = (int(x) for x in s["date"].split("-"))
        cand = datetime(y, m, d, hh, mm, tzinfo=tz)
        return iso(cand.astimezone(ZoneInfo("UTC"))) if cand > local_after else None
    days = list(range(7)) if s.get("kind") == "daily" else (s.get("days") or [0])
    for add in range(8):
        day = (local_after + timedelta(days=add)).date()
        cand = datetime(day.year, day.month, day.day, hh, mm, tzinfo=tz)
        if cand > local_after and cand.weekday() in days:
            return iso(cand.astimezone(ZoneInfo("UTC")))
    return None


def describe(s: dict) -> str:
    if s.get("kind") == "once":
        return f"El {s.get('date')} a las {s.get('time')}"
    if s.get("kind") == "daily":
        return f"Cada día a las {s.get('time')}"
    return "Cada " + ", ".join(DAY_NAMES[d] for d in sorted(s.get("days") or [0])) + f" a las {s.get('time')}"


async def _validate(user_id, body: ScheduleIn):
    if not await db.skills.find_one({"id": body.skill_id, "user_id": user_id}):
        raise HTTPException(400, "Habilidad no encontrada")
    if not await db.devices.find_one({"id": body.device_id, "user_id": user_id}):
        raise HTTPException(400, "PC no encontrado")
    try:
        ZoneInfo(body.tz)
        hh, mm = (int(x) for x in body.time.split(":"))
        assert 0 <= hh < 24 and 0 <= mm < 60
    except Exception:
        raise HTTPException(400, "Hora o zona horaria no válida")


@router.get("/schedules")
async def list_schedules(user_id: str = Depends(uid)):
    return await db.schedules.find({"user_id": user_id}, {"_id": 0}).sort("created_at", -1).to_list(200)


@router.post("/schedules")
async def create_schedule(body: ScheduleIn, user_id: str = Depends(uid)):
    await _validate(user_id, body)
    doc = {"id": new_id(), "user_id": user_id, **body.model_dump(), "created_at": iso(), "last_run": None}
    doc["label"] = describe(doc)
    doc["next_run"] = compute_next(doc, now()) if doc["enabled"] else None
    await db.schedules.insert_one(dict(doc))
    return doc


@router.put("/schedules/{sid}")
async def update_schedule(sid: str, body: ScheduleIn, user_id: str = Depends(uid)):
    if not await db.schedules.find_one({"id": sid, "user_id": user_id}):
        raise HTTPException(404, "Tarea no encontrada")
    await _validate(user_id, body)
    upd = body.model_dump()
    upd["label"] = describe(upd)
    upd["next_run"] = compute_next(upd, now()) if upd["enabled"] else None
    await db.schedules.update_one({"id": sid}, {"$set": upd})
    return clean(await db.schedules.find_one({"id": sid}))


@router.delete("/schedules/{sid}")
async def delete_schedule(sid: str, user_id: str = Depends(uid)):
    if (await db.schedules.delete_one({"id": sid, "user_id": user_id})).deleted_count == 0:
        raise HTTPException(404, "Tarea no encontrada")
    return {"ok": True}


async def _missed(s, reason):
    dev = await db.devices.find_one({"id": s["device_id"]}) or {}
    run = {"device_name": dev.get("name", ""), "id": new_id(), "user_id": s["user_id"], "skill_id": s["skill_id"], "skill_name": s.get("name") or "Tarea programada",
           "device_id": s["device_id"], "trigger": "schedule", "schedule_id": s["id"], "status": "missed", "error": reason,
           "log": [{"at": iso(), "msg": reason, "status": "warning"}], "shots": [], "started_at": iso(), "finished_at": iso()}
    await db.runs.insert_one(run)
    await notify(s["user_id"], "error", "Tarea programada perdida", f"{s.get('name')}: {reason}", "/tareas")


async def scheduler_tick():
    t = now()
    due = await db.schedules.find({"enabled": True, "next_run": {"$ne": None, "$lte": iso(t)}}).to_list(200)
    for s in due:
        claimed = await db.schedules.find_one_and_update(
            {"id": s["id"], "next_run": s["next_run"]},
            {"$set": {"next_run": compute_next(s, t), "last_run": iso(t)}})
        if not claimed:
            continue  # another tick already took it: never run twice
        if t - datetime.fromisoformat(s["next_run"]) > GRACE:
            await _missed(s, "El servidor no estaba disponible a la hora programada")
        elif not hub.online(s["device_id"]):
            await _missed(s, "El PC estaba apagado o desconectado a la hora programada. No se ejecutará más tarde.")
        else:
            try:
                await start_run(s["user_id"], s["skill_id"], s["device_id"], s.get("variables") or {}, "schedule", s["id"])
            except Exception as e:
                await _missed(s, str(e))
        if s.get("kind") == "once":
            await db.schedules.update_one({"id": s["id"]}, {"$set": {"enabled": False}})


async def scheduler_loop():
    while True:
        try:
            await scheduler_tick()
        except Exception as e:
            log.error("scheduler: %s", e)
        await asyncio.sleep(20)


@router.post("/cron/tick")
async def cron_tick(request: Request, bg: BackgroundTasks):
    # Cron endpoints must ack 2xx immediately; enqueue/background the actual work.
    auth = request.headers.get("authorization", "")
    secret = os.environ.get("WEBHOOK_CRON_SECRET", "")
    if not secret or not auth.startswith("Bearer ") or not hmac.compare_digest(auth[7:], secret):
        raise HTTPException(401, "unauthorized")
    run_id = request.headers.get("x-webhook-id") or new_id()
    res = await db.cron_runs.update_one({"run_id": run_id}, {"$setOnInsert": {"run_id": run_id, "at": iso()}}, upsert=True)
    if res.upserted_id is not None:
        bg.add_task(scheduler_tick)
    return {"accepted": True}
