import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from clerk_auth import verify_session_token
from core import db, is_stopped, log_activity, new_id
from hub import hub

router = APIRouter(prefix="/api")
SESSIONS: dict[str, dict] = {}  # device_id -> {"id", "user_id", "viewers": set}


async def on_frame(device_id, msg):
    s = SESSIONS.get(device_id)
    if not s:
        return
    for ws in list(s["viewers"]):
        try:
            await ws.send_json({"type": "frame", **{k: msg.get(k) for k in ("image", "width", "height", "error")}})
        except Exception:
            s["viewers"].discard(ws)


async def stop_user_sessions(user_id):
    for did, s in list(SESSIONS.items()):
        if s["user_id"] == user_id:
            for ws in list(s["viewers"]):
                try:
                    await ws.send_json({"type": "ended", "reason": "Parada de emergencia"})
                    await ws.close()
                except Exception:
                    pass


@router.websocket("/remote/ws")
async def remote_ws(ws: WebSocket, token: str = "", device_id: str = ""):
    await ws.accept()
    try:
        user_id = verify_session_token(token)["sub"]
    except Exception:
        await ws.close(code=4001)
        return
    dev = await db.devices.find_one({"id": device_id, "user_id": user_id, "revoked": False})
    if not dev or not hub.online(device_id):
        await ws.send_json({"type": "ended", "reason": "El PC no está conectado"})
        await ws.close()
        return
    if await is_stopped(user_id):
        await ws.send_json({"type": "ended", "reason": "Parada de emergencia activa"})
        await ws.close()
        return
    s = SESSIONS.get(device_id)
    if not s:
        s = SESSIONS[device_id] = {"id": new_id(), "user_id": user_id, "viewers": set()}
        await hub.send_control(user_id, {"type": "remote_start", "session": s["id"], "fps": 4, "quality": 50, "max_width": 1280}, device_id)
        await log_activity(user_id, "remote", "Control remoto iniciado", dev["name"], device_id)
    s["viewers"].add(ws)
    try:
        while True:
            msg = json.loads(await ws.receive_text())
            if msg.get("type") == "input" and not await is_stopped(user_id):
                await hub.send_control(user_id, {"type": "remote_input", "event": msg.get("event") or {}}, device_id)
            elif msg.get("type") == "config":
                await hub.send_control(user_id, {"type": "remote_config", **{k: msg[k] for k in ("fps", "quality", "max_width") if k in msg}}, device_id)
    except (WebSocketDisconnect, RuntimeError, json.JSONDecodeError):
        pass
    finally:
        s["viewers"].discard(ws)
        if not s["viewers"] and SESSIONS.get(device_id) is s:
            SESSIONS.pop(device_id, None)
            await hub.send_control(user_id, {"type": "remote_stop"}, device_id)
            await log_activity(user_id, "remote", "Control remoto terminado", dev["name"], device_id)
