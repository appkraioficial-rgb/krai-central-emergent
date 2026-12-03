import asyncio
import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from core import clean, db, iso, log_activity, new_id, now, uid
from routes_control import run_cmd
from routes_devices import own_device
from routes_extra import _fernet

router = APIRouter(prefix="/api")


# ---------- Dispositivos cercanos ----------
@router.post("/devices/{device_id}/scan")
async def scan(device_id: str, user_id: str = Depends(uid)):
    dev = await own_device(user_id, device_id)
    data = await run_cmd(user_id, device_id, "scan_network", {}, source="scan", timeout=90)
    doc = {"user_id": user_id, "device_id": device_id, "device_name": dev["name"], "at": iso(), **data}
    await db.network_scans.update_one({"user_id": user_id, "device_id": device_id}, {"$set": doc}, upsert=True)
    await log_activity(user_id, "device", "Búsqueda en la red", f"{len(data.get('devices', []))} dispositivos en {data.get('network')}", device_id)
    return doc


@router.get("/network")
async def last_scans(user_id: str = Depends(uid)):
    return await db.network_scans.find({"user_id": user_id}, {"_id": 0}).sort("at", -1).to_list(20)


class InviteIn(BaseModel):
    ip: str
    server: str


@router.post("/devices/{device_id}/invite")
async def invite(device_id: str, body: InviteIn, user_id: str = Depends(uid)):
    dev = await own_device(user_id, device_id)
    if not re.match(r"^\d+\.\d+\.\d+\.\d+$", body.ip) or not body.server.startswith("https://"):
        raise HTTPException(400, "Datos no válidos")
    code = f"{secrets.randbelow(10**6):06d}"
    await db.pairing_codes.insert_one({"code": code, "user_id": user_id, "used": False, "via": "lan",
                                       "expires_at": iso(now() + timedelta(minutes=10)), "created_at": iso()})
    res = await run_cmd(user_id, device_id, "invite_pairing", {"ip": body.ip, "server": body.server, "code": code, "from": f"(desde {dev['name']})"})
    if res.get("status") != "shown":
        raise HTTPException(409, {"already_paired": "Ese PC ya está vinculado", "no_response": "Ese PC no respondió: abre KRAI Agent Next en él"}.get(res.get("status"), "No se pudo enviar la invitación"))
    await log_activity(user_id, "device", "Invitación de vinculación enviada", body.ip, device_id)
    return {"ok": True}


# ---------- Alexa ----------
def _hash(t):
    return hashlib.sha256(t.encode()).hexdigest()


@router.get("/alexa")
async def alexa_cfg(user_id: str = Depends(uid)):
    c = await db.alexa.find_one({"user_id": user_id}) or {}
    token = _fernet.decrypt(c["token_enc"].encode()).decode() if c.get("token_enc") else None
    return {"configured": bool(token), "token": token, "skill_id": c.get("skill_id", ""), "last_used_at": c.get("last_used_at")}


@router.post("/alexa/token")
async def alexa_token(user_id: str = Depends(uid)):
    t = secrets.token_urlsafe(24)
    await db.alexa.update_one({"user_id": user_id}, {"$set": {"token_hash": _hash(t), "token_enc": _fernet.encrypt(t.encode()).decode(),
                                                              "created_at": iso()}}, upsert=True)
    await log_activity(user_id, "security", "Enlace de Alexa generado", "El enlace anterior deja de funcionar")
    return {"token": t}


class SkillIn(BaseModel):
    skill_id: str


@router.put("/alexa")
async def alexa_skill(body: SkillIn, user_id: str = Depends(uid)):
    if body.skill_id and not body.skill_id.startswith("amzn1.ask.skill."):
        raise HTTPException(400, "El ID de skill empieza por amzn1.ask.skill.")
    await db.alexa.update_one({"user_id": user_id}, {"$set": {"skill_id": body.skill_id.strip()}}, upsert=True)
    return {"ok": True}


@router.delete("/alexa")
async def alexa_off(user_id: str = Depends(uid)):
    await db.alexa.update_one({"user_id": user_id}, {"$unset": {"token_hash": "", "token_enc": ""}})
    return {"ok": True}


def _say(text, end=True):
    return {"version": "1.0", "response": {"outputSpeech": {"type": "PlainText", "text": text[:7000]}, "shouldEndSession": end,
            **({} if end else {"reprompt": {"outputSpeech": {"type": "PlainText", "text": "¿Qué quieres que haga?"}}})}}


STOP_RE = re.compile(r"^(todo|(para|pare|parar|párate|detén|deten|detener|detenlo|stop)(\s+(lo\s+)?todo)?)[.!]?$", re.I)


@router.post("/alexa/hook/{token}")
async def alexa_hook(token: str, request: Request):
    cfg = await db.alexa.find_one({"token_hash": _hash(token)})
    if not cfg:
        raise HTTPException(404, "not found")
    body = await request.json()
    app_id = ((body.get("context") or {}).get("System") or {}).get("application", {}).get("applicationId") \
        or ((body.get("session") or {}).get("application") or {}).get("applicationId")
    if cfg.get("skill_id") and app_id != cfg["skill_id"]:
        raise HTTPException(403, "skill no autorizada")
    req = body.get("request") or {}
    try:
        ts = datetime.fromisoformat(req.get("timestamp", "").replace("Z", "+00:00"))
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        if abs((now() - ts).total_seconds()) > 150:
            raise HTTPException(400, "petición caducada")
    except ValueError:
        raise HTTPException(400, "petición no válida")
    user_id = cfg["user_id"]
    await db.alexa.update_one({"user_id": user_id}, {"$set": {"last_used_at": iso()}})
    kind = req.get("type")
    if kind == "LaunchRequest":
        return _say("Hola, soy KRAI. ¿Qué quieres que haga?", end=False)
    if kind != "IntentRequest":
        return _say("Hasta luego.")
    intent = req.get("intent") or {}
    name = intent.get("name")
    if name in ("AMAZON.StopIntent", "AMAZON.CancelIntent", "AMAZON.NavigateHomeIntent"):
        return _say("Hasta luego.")
    if name == "AMAZON.HelpIntent":
        return _say("Pídeme cosas como: haz una captura del PC del estudio, o ejecuta la habilidad de exportar fotos. "
                    "Para detenerlo todo di: para todo.", end=False)
    if name == "StopAllIntent":
        from routes_control import emergency_stop
        await log_activity(user_id, "voice", "Orden por voz (Alexa)", "parar todo")
        await emergency_stop(user_id=user_id)
        return _say("Hecho. He detenido todo. Para reanudar, pulsa Reanudar en la app.")
    orden = (((intent.get("slots") or {}).get("orden") or {}).get("value") or "").strip()
    if not orden:
        return _say("No te he entendido. ¿Qué quieres que haga?", end=False)
    await log_activity(user_id, "voice", "Orden por voz (Alexa)", orden)
    if STOP_RE.match(orden.strip()):
        from routes_control import emergency_stop
        await emergency_stop(user_id=user_id)
        return _say("Hecho. He detenido todo. Para reanudar, pulsa Reanudar en la app.")
    from ai import CHAT_TASKS, run_chat_task
    from routes_threads import thread_for
    task_id, thread_id = new_id(), await thread_for(user_id, "Alexa")
    await db.chat_messages.insert_one({"id": new_id(), "user_id": user_id, "role": "user", "content": f"(Alexa) {orden}",
                                       "task_id": task_id, "thread_id": thread_id, "created_at": iso()})
    task = asyncio.create_task(run_chat_task(user_id, task_id, orden, thread_id))
    CHAT_TASKS[task_id] = task
    try:
        await asyncio.wait_for(asyncio.shield(task), 7.0)
    except asyncio.TimeoutError:
        return _say("Entendido, estoy en ello. Verás el progreso y el resultado en la app.")
    msg = clean(await db.chat_messages.find_one({"task_id": task_id, "role": "assistant"}))
    text = re.sub(r"[*#`_>\[\]]", "", (msg or {}).get("content", "Hecho."))
    return _say(text[:600] or "Hecho.")
