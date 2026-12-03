import asyncio
import os
import tempfile

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel

from ai import CHAT_TASKS, run_chat_task, teach_convert
from core import EMERGENT_KEY, clean, db, iso, log_activity, new_id, uid
from hub import AgentOffline, CommandError, hub
from routes_control import run_cmd
from routes_devices import own_device
from runner import RUNS, resume_run, save_correction, start_run

router = APIRouter(prefix="/api")
SKILL_FIELDS = ("name", "description", "steps", "variables", "requires", "permissions", "device_overrides", "limits")


class SkillIn(BaseModel):
    name: str
    description: str = ""
    steps: list = []
    variables: list = []
    requires: list = []
    permissions: dict = {"folders": [], "programs": []}
    device_overrides: dict = {}
    limits: dict = {"max_steps": 60, "max_minutes": 20}
    note: str = ""


def _with_ids(steps):
    for s in steps:
        s.setdefault("id", new_id())
        s.setdefault("notes", [])
    return steps


async def own_skill(user_id, sid):
    s = await db.skills.find_one({"id": sid, "user_id": user_id})
    if not s:
        raise HTTPException(404, "Habilidad no encontrada")
    return s


async def create_skill_doc(user_id, data: dict, origin="manual"):
    doc = {"id": new_id(), "user_id": user_id, **{k: data.get(k) for k in SKILL_FIELDS if k in data},
           "version": 1, "corrections": [], "origin": origin, "created_at": iso(), "updated_at": iso()}
    doc.setdefault("permissions", {"folders": [], "programs": []})
    doc.setdefault("limits", {"max_steps": 60, "max_minutes": 20})
    for k in ("variables", "requires"):
        doc.setdefault(k, [])
    doc.setdefault("device_overrides", {})
    doc["steps"] = _with_ids(doc.get("steps") or [])
    await db.skills.insert_one(dict(doc))
    await db.skill_versions.insert_one({"id": new_id(), "skill_id": doc["id"], "user_id": user_id, "version": 1,
                                        "snapshot": {k: doc.get(k) for k in SKILL_FIELDS}, "note": "Versión inicial", "at": iso()})
    await log_activity(user_id, "skill", "Habilidad creada", doc["name"])
    return clean(doc)


@router.get("/skills")
async def list_skills(user_id: str = Depends(uid)):
    return await db.skills.find({"user_id": user_id}, {"_id": 0}).sort("updated_at", -1).to_list(300)


@router.post("/skills")
async def create_skill(body: SkillIn, user_id: str = Depends(uid)):
    return await create_skill_doc(user_id, body.model_dump())


@router.get("/skills/{sid}")
async def get_skill(sid: str, user_id: str = Depends(uid)):
    return clean(await own_skill(user_id, sid))


@router.put("/skills/{sid}")
async def update_skill(sid: str, body: SkillIn, user_id: str = Depends(uid)):
    s = await own_skill(user_id, sid)
    data = body.model_dump()
    data["steps"] = _with_ids(data["steps"])
    version = s.get("version", 1) + 1
    upd = {**{k: data[k] for k in SKILL_FIELDS}, "version": version, "updated_at": iso()}
    await db.skills.update_one({"id": sid}, {"$set": upd})
    await db.skill_versions.insert_one({"id": new_id(), "skill_id": sid, "user_id": user_id, "version": version,
                                        "snapshot": {k: data[k] for k in SKILL_FIELDS}, "note": body.note or "Edición", "at": iso()})
    return clean(await db.skills.find_one({"id": sid}))


@router.delete("/skills/{sid}")
async def delete_skill(sid: str, user_id: str = Depends(uid)):
    await own_skill(user_id, sid)
    await db.skills.delete_one({"id": sid, "user_id": user_id})
    await db.schedules.update_many({"skill_id": sid, "user_id": user_id}, {"$set": {"enabled": False}})
    return {"ok": True}


@router.get("/skills/{sid}/versions")
async def versions(sid: str, user_id: str = Depends(uid)):
    await own_skill(user_id, sid)
    return await db.skill_versions.find({"skill_id": sid, "user_id": user_id}, {"_id": 0}).sort("version", -1).to_list(100)


@router.post("/skills/{sid}/restore/{version}")
async def restore(sid: str, version: int, user_id: str = Depends(uid)):
    s = await own_skill(user_id, sid)
    v = await db.skill_versions.find_one({"skill_id": sid, "user_id": user_id, "version": version})
    if not v:
        raise HTTPException(404, "Versión no encontrada")
    new_v = s.get("version", 1) + 1
    await db.skills.update_one({"id": sid}, {"$set": {**v["snapshot"], "version": new_v, "updated_at": iso()}})
    await db.skill_versions.insert_one({"id": new_id(), "skill_id": sid, "user_id": user_id, "version": new_v,
                                        "snapshot": v["snapshot"], "note": f"Restaurada desde v{version}", "at": iso()})
    return clean(await db.skills.find_one({"id": sid}))


class CorrectionIn(BaseModel):
    text: str
    step_id: str | None = None


@router.post("/skills/{sid}/corrections")
async def add_correction(sid: str, body: CorrectionIn, user_id: str = Depends(uid)):
    await own_skill(user_id, sid)
    return await save_correction(user_id, sid, body.text, body.step_id)


class RunIn(BaseModel):
    device_id: str
    variables: dict = {}


@router.post("/skills/{sid}/run")
async def run_skill(sid: str, body: RunIn, user_id: str = Depends(uid)):
    await own_skill(user_id, sid)
    try:
        return await start_run(user_id, sid, body.device_id, body.variables)
    except AgentOffline as e:
        raise HTTPException(409, str(e))
    except CommandError as e:
        raise HTTPException(400, str(e))


@router.get("/runs")
async def list_runs(skill_id: str | None = None, schedule_id: str | None = None, user_id: str = Depends(uid)):
    q = {"user_id": user_id}
    if skill_id:
        q["skill_id"] = skill_id
    if schedule_id:
        q["schedule_id"] = schedule_id
    return await db.runs.find(q, {"_id": 0, "log": 0}).sort("started_at", -1).to_list(100)


@router.get("/runs/{rid}")
async def get_run(rid: str, user_id: str = Depends(uid)):
    r = await db.runs.find_one({"id": rid, "user_id": user_id}, {"_id": 0})
    if not r:
        raise HTTPException(404, "Ejecución no encontrada")
    return r


class ResumeIn(BaseModel):
    correction: str | None = None


@router.post("/runs/{rid}/resume")
async def resume(rid: str, body: ResumeIn, user_id: str = Depends(uid)):
    r = await get_run(rid, user_id)
    await hub.send_control(user_id, {"type": "resume"}, r["device_id"])
    if not resume_run(rid, body.correction):
        raise HTTPException(409, "La ejecución ya no está activa")
    await db.runs.update_one({"id": rid}, {"$set": {"status": "running", "pause_reason": None}})
    return {"ok": True}


@router.post("/runs/{rid}/cancel")
async def cancel(rid: str, user_id: str = Depends(uid)):
    await get_run(rid, user_id)
    ctl = RUNS.get(rid)
    if ctl:
        ctl["task"].cancel()
    return {"ok": True}


# ---------- Teach mode ----------
class DeviceIn(BaseModel):
    device_id: str


@router.post("/teach/record/start")
async def record_start(body: DeviceIn, user_id: str = Depends(uid)):
    await own_device(user_id, body.device_id)
    return await run_cmd(user_id, body.device_id, "record_start", {}, source="teach")


@router.post("/teach/record/stop")
async def record_stop(body: DeviceIn, user_id: str = Depends(uid)):
    await own_device(user_id, body.device_id)
    return await run_cmd(user_id, body.device_id, "record_stop", {}, source="teach", timeout=60)


class TeachIn(BaseModel):
    device_id: str | None = None
    events: list = []
    explanation: str = ""
    name: str = ""


@router.post("/teach/convert")
async def teach(body: TeachIn, user_id: str = Depends(uid)):
    plugins = []
    if body.device_id:
        dev = await own_device(user_id, body.device_id)
        plugins = dev.get("plugins", [])
    if not body.events and not body.explanation.strip():
        raise HTTPException(400, "Graba la tarea o explícala con texto o voz")
    try:
        data = await teach_convert(user_id, body.events, body.explanation, body.name, plugins)
    except Exception as e:
        raise HTTPException(502, f"No se pudo convertir la grabación: {e}")
    return await create_skill_doc(user_id, data, "teach")


@router.post("/transcribe")
async def transcribe(file: UploadFile = File(...), user_id: str = Depends(uid)):
    from emergentintegrations.llm.openai import OpenAISpeechToText
    raw = await file.read()
    if len(raw) > 24 * 1024 * 1024:
        raise HTTPException(413, "Audio demasiado largo")
    suffix = os.path.splitext(file.filename or "a.webm")[1] or ".webm"
    with tempfile.NamedTemporaryFile(suffix=suffix) as tmp:
        tmp.write(raw)
        tmp.flush()
        with open(tmp.name, "rb") as f:
            resp = await OpenAISpeechToText(api_key=EMERGENT_KEY).transcribe(file=f, model="whisper-1", response_format="json", language="es")
    return {"text": resp.text}


# ---------- Chat & memory ----------
class ChatIn(BaseModel):
    text: str


@router.post("/chat")
async def chat(body: ChatIn, user_id: str = Depends(uid)):
    if not body.text.strip():
        raise HTTPException(400, "Mensaje vacío")
    task_id = new_id()
    await db.chat_messages.insert_one({"id": new_id(), "user_id": user_id, "role": "user", "content": body.text,
                                       "task_id": task_id, "created_at": iso()})
    CHAT_TASKS[task_id] = asyncio.create_task(run_chat_task(user_id, task_id, body.text))
    return {"task_id": task_id}


@router.get("/chat/messages")
async def chat_messages(user_id: str = Depends(uid)):
    msgs = await db.chat_messages.find({"user_id": user_id}, {"_id": 0}).sort("created_at", -1).to_list(60)
    return list(reversed(msgs))


@router.delete("/chat/messages")
async def clear_chat(user_id: str = Depends(uid)):
    await db.chat_messages.delete_many({"user_id": user_id})
    return {"ok": True}


@router.get("/memory")
async def memory(user_id: str = Depends(uid)):
    return await db.memory.find({"user_id": user_id}, {"_id": 0}).sort("at", -1).to_list(200)


class MemoryIn(BaseModel):
    fact: str


@router.post("/memory")
async def add_memory(body: MemoryIn, user_id: str = Depends(uid)):
    doc = {"id": new_id(), "user_id": user_id, "fact": body.fact[:500], "at": iso()}
    await db.memory.insert_one(dict(doc))
    return doc


@router.delete("/memory/{mid}")
async def del_memory(mid: str, user_id: str = Depends(uid)):
    await db.memory.delete_one({"id": mid, "user_id": user_id})
    return {"ok": True}
