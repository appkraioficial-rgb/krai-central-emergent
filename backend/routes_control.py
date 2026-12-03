import asyncio
import base64
import hashlib

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel

from core import (cancel_all_confirmations, clean, db, iso, load_screenshot, log_activity, new_id, notify,
                  resolve_confirmation, save_screenshot, uid, users)
from hub import AgentOffline, CommandError, hub
from routes_devices import own_device

router = APIRouter(prefix="/api")
DIRECT = {"list_dir", "copy", "move", "delete", "mkdir", "list_processes", "open_app", "close_app",
          "screenshot", "sys_info", "check_program", "run_command", "list_plugins"}
NEEDS_CONFIRM = {"delete", "run_command"}
CHUNK = 256 * 1024


class CommandIn(BaseModel):
    action: str
    params: dict = {}
    request_id: str | None = None
    confirmed: bool = False


async def run_cmd(user_id, device_id, action, params, request_id=None, source="manual", timeout=60):
    try:
        return await hub.send_command(user_id, device_id, action, params, timeout, request_id, source)
    except AgentOffline as e:
        raise HTTPException(409, str(e))
    except CommandError as e:
        raise HTTPException(400 if e.code != "duplicate" else 409, str(e))


@router.post("/devices/{device_id}/command")
async def direct_command(device_id: str, body: CommandIn, user_id: str = Depends(uid)):
    await own_device(user_id, device_id)
    if body.action not in DIRECT:
        raise HTTPException(400, "Acción no permitida desde aquí")
    if body.action in NEEDS_CONFIRM and not body.confirmed:
        raise HTTPException(428, "Esta acción necesita confirmación")
    data = await run_cmd(user_id, device_id, body.action, body.params, body.request_id)
    if body.action == "screenshot" and data.get("image"):
        sid = await save_screenshot(user_id, data.pop("image"), device_id)
        data["shot_id"] = sid
    return data


@router.get("/screenshots")
async def list_shots(device_id: str | None = None, user_id: str = Depends(uid)):
    q = {"user_id": user_id, "is_deleted": False}
    if device_id:
        q["device_id"] = device_id
    return await db.screenshots.find(q, {"_id": 0, "storage_path": 0}).sort("at", -1).to_list(30)


@router.get("/screenshots/{sid}")
async def get_shot(sid: str, user_id: str = Depends(uid)):
    data = await load_screenshot(user_id, sid)
    if data is None:
        raise HTTPException(404, "Captura no encontrada")
    return Response(data, media_type="image/jpeg")


# ---------- PC-to-PC transfers ----------
class TransferIn(BaseModel):
    src_device: str
    src_path: str
    dst_device: str
    dst_path: str


async def _do_transfer(user_id, tid):
    t = await db.transfers.find_one({"id": tid})
    async def upd(**kw):
        await db.transfers.update_one({"id": tid}, {"$set": kw})
        await users.send(user_id, {"type": "transfer", "item": clean(await db.transfers.find_one({"id": tid}))})
    try:
        st = await hub.send_command(user_id, t["src_device"], "file_hash", {"path": t["src_path"]}, 600, source="transfer")
        size, src_hash = st["size"], st["sha256"]
        await upd(status="sending", size=size)
        offset, sha = 0, hashlib.sha256()
        while True:
            ch = await hub.send_command(user_id, t["src_device"], "read_chunk",
                                        {"path": t["src_path"], "offset": offset, "size": CHUNK}, 60, source="transfer")
            raw = base64.b64decode(ch["data"])
            sha.update(raw)
            await hub.send_command(user_id, t["dst_device"], "write_chunk",
                                   {"path": t["dst_path"], "offset": offset, "data": ch["data"],
                                    "truncate": offset == 0, "temp": True}, 60, source="transfer")
            offset += len(raw)
            await upd(sent=offset)
            if ch.get("eof") or not raw:
                break
        dst = await hub.send_command(user_id, t["dst_device"], "finalize_file",
                                     {"path": t["dst_path"], "sha256": src_hash}, 600, source="transfer")
        if dst.get("sha256") != src_hash or sha.hexdigest() != src_hash:
            raise CommandError("La comprobación final no coincide: el archivo no llegó completo.")
        await upd(status="done", finished_at=iso(), sha256=src_hash)
        await log_activity(user_id, "transfer", "Archivo enviado", f"{t['src_path']} → {t['dst_path']}", t["dst_device"])
        await notify(user_id, "success", "Transferencia completada", t["dst_path"], "/dispositivos")
    except (AgentOffline, CommandError, KeyError) as e:
        await upd(status="failed", error=str(e), finished_at=iso())
        await notify(user_id, "error", "Transferencia fallida", str(e), "/dispositivos")


@router.post("/transfers")
async def create_transfer(body: TransferIn, bg: BackgroundTasks, user_id: str = Depends(uid)):
    await own_device(user_id, body.src_device)
    await own_device(user_id, body.dst_device)
    doc = {"id": new_id(), "user_id": user_id, **body.model_dump(), "status": "starting", "sent": 0, "size": 0, "created_at": iso()}
    await db.transfers.insert_one(dict(doc))
    bg.add_task(_do_transfer, user_id, doc["id"])
    return doc


@router.get("/transfers")
async def list_transfers(user_id: str = Depends(uid)):
    return await db.transfers.find({"user_id": user_id}, {"_id": 0}).sort("created_at", -1).to_list(30)


# ---------- Activity, notices, confirmations, stop ----------
@router.get("/activity")
async def activity(limit: int = 200, user_id: str = Depends(uid)):
    return await db.activity.find({"user_id": user_id}, {"_id": 0}).sort("at", -1).to_list(min(limit, 500))


@router.get("/notices")
async def notices(user_id: str = Depends(uid)):
    return await db.notices.find({"user_id": user_id}, {"_id": 0}).sort("at", -1).to_list(50)


@router.post("/notices/read-all")
async def notices_read(user_id: str = Depends(uid)):
    await db.notices.update_many({"user_id": user_id}, {"$set": {"read": True}})
    return {"ok": True}


@router.get("/confirmations")
async def confirmations(status: str = "pending", user_id: str = Depends(uid)):
    return await db.confirmations.find({"user_id": user_id, "status": status}, {"_id": 0}).sort("created_at", -1).to_list(50)


class ConfirmIn(BaseModel):
    approve: bool


@router.post("/confirmations/{cid}")
async def confirm(cid: str, body: ConfirmIn, user_id: str = Depends(uid)):
    if not await resolve_confirmation(user_id, cid, body.approve):
        raise HTTPException(404, "Confirmación no encontrada o ya resuelta")
    return {"ok": True}


@router.get("/state")
async def state(user_id: str = Depends(uid)):
    st = await db.user_state.find_one({"user_id": user_id}) or {}
    return {"stopped": bool(st.get("stopped")), "stopped_at": st.get("stopped_at")}


@router.post("/stop")
async def emergency_stop(user_id: str = Depends(uid)):
    await db.user_state.update_one({"user_id": user_id}, {"$set": {"stopped": True, "stopped_at": iso()}}, upsert=True)
    await hub.send_control(user_id, {"type": "stop"})
    from runner import cancel_user_runs
    await cancel_user_runs(user_id)
    await cancel_all_confirmations(user_id)
    from routes_remote import stop_user_sessions
    await stop_user_sessions(user_id)
    await log_activity(user_id, "security", "PARADA DE EMERGENCIA", "Todo detenido", status="failed")
    await users.send(user_id, {"type": "state", "stopped": True})
    return {"stopped": True}


@router.post("/resume")
async def resume_all(user_id: str = Depends(uid)):
    await db.user_state.update_one({"user_id": user_id}, {"$set": {"stopped": False}}, upsert=True)
    await hub.send_control(user_id, {"type": "resume"})
    await log_activity(user_id, "security", "Agente reanudado")
    await users.send(user_id, {"type": "state", "stopped": False})
    return {"stopped": False}


@router.get("/dashboard")
async def dashboard(user_id: str = Depends(uid)):
    devices = await db.devices.find({"user_id": user_id, "revoked": False}, {"_id": 0, "key_hash": 0}).to_list(100)
    for d in devices:
        d["online"] = hub.online(d["id"])
    return {
        "devices": devices,
        "skills": await db.skills.count_documents({"user_id": user_id}),
        "schedules": await db.schedules.find({"user_id": user_id, "enabled": True}, {"_id": 0}).sort("next_run", 1).to_list(5),
        "runs": await db.runs.find({"user_id": user_id}, {"_id": 0, "log": 0}).sort("started_at", -1).to_list(6),
        "pending_confirmations": await db.confirmations.count_documents({"user_id": user_id, "status": "pending"}),
        "notices": await db.notices.find({"user_id": user_id}, {"_id": 0}).sort("at", -1).to_list(5),
    }
