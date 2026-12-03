import asyncio
import hashlib
import io
import json
import secrets
import zipfile
from datetime import timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import Response
from pydantic import BaseModel

from clerk_auth import verify_session_token
from core import clean, db, iso, log_activity, new_id, notify, now, uid, users
from hub import hub

router = APIRouter(prefix="/api")
AGENT_DIR = Path(__file__).parent.parent / "windows-agent"


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def public_device(d: dict) -> dict:
    d = clean(d)
    d.pop("key_hash", None)
    d["online"] = hub.online(d["id"])
    return d


@router.post("/devices/pairing-code")
async def pairing_code(user_id: str = Depends(uid)):
    code = f"{secrets.randbelow(10**6):06d}"
    expires = now() + timedelta(minutes=10)
    await db.pairing_codes.insert_one({"code": code, "user_id": user_id, "used": False, "expires_at": iso(expires), "created_at": iso()})
    return {"code": code, "expires_at": iso(expires)}


class PairIn(BaseModel):
    code: str
    name: str = ""
    hostname: str = ""
    os: str = ""


@router.post("/agent/pair")
async def agent_pair(body: PairIn):
    pc = await db.pairing_codes.find_one_and_update(
        {"code": body.code.strip(), "used": False, "expires_at": {"$gt": iso()}},
        {"$set": {"used": True, "used_at": iso()}})
    if not pc:
        raise HTTPException(400, "Código no válido, ya usado o caducado")
    key = secrets.token_urlsafe(32)
    dev = {"id": new_id(), "user_id": pc["user_id"], "name": body.name or body.hostname or "PC Windows",
           "hostname": body.hostname, "os": body.os, "key_hash": _hash(key), "revoked": False,
           "created_at": iso(), "last_seen": iso(), "info": {}}
    await db.devices.insert_one(dict(dev))
    await log_activity(pc["user_id"], "device", "PC vinculado", dev["name"], dev["id"])
    await notify(pc["user_id"], "success", "Nuevo PC vinculado", dev["name"], "/dispositivos")
    return {"device_id": dev["id"], "device_key": key, "name": dev["name"]}


@router.get("/devices")
async def list_devices(user_id: str = Depends(uid)):
    docs = await db.devices.find({"user_id": user_id}).sort("created_at", 1).to_list(200)
    return [public_device(d) for d in docs]


async def own_device(user_id, device_id) -> dict:
    d = await db.devices.find_one({"id": device_id, "user_id": user_id})
    if not d:
        raise HTTPException(404, "PC no encontrado")
    return d


class DevicePatch(BaseModel):
    name: str


@router.patch("/devices/{device_id}")
async def rename_device(device_id: str, body: DevicePatch, user_id: str = Depends(uid)):
    await own_device(user_id, device_id)
    await db.devices.update_one({"id": device_id}, {"$set": {"name": body.name}})
    return public_device(await db.devices.find_one({"id": device_id}))


@router.post("/devices/{device_id}/revoke")
async def revoke_device(device_id: str, user_id: str = Depends(uid)):
    d = await own_device(user_id, device_id)
    await db.devices.update_one({"id": device_id}, {"$set": {"revoked": True, "revoked_at": iso()}})
    await hub.kick(device_id)
    await log_activity(user_id, "security", "Clave anulada", d["name"], device_id)
    return {"ok": True}


@router.delete("/devices/{device_id}")
async def delete_device(device_id: str, user_id: str = Depends(uid)):
    await own_device(user_id, device_id)
    await hub.kick(device_id)
    await db.devices.delete_one({"id": device_id})
    return {"ok": True}


@router.get("/agent/download")
async def agent_download():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in AGENT_DIR.rglob("*"):
            if f.is_file() and "__pycache__" not in f.parts:
                z.write(f, f"krai-agent-next/{f.relative_to(AGENT_DIR)}")
    return Response(buf.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": "attachment; filename=krai-agent-next.zip"})


@router.websocket("/agent/ws")
async def agent_ws(ws: WebSocket):
    await ws.accept()
    try:
        hello = json.loads(await asyncio.wait_for(ws.receive_text(), 15))
    except Exception:
        await ws.close(code=4000)
        return
    dev = await db.devices.find_one({"id": hello.get("device_id")})
    if not dev or dev.get("revoked") or dev["key_hash"] != _hash(hello.get("key", "")):
        await ws.send_json({"type": "error", "error": "unauthorized"})
        await ws.close(code=4001)
        return
    device_id, user_id = dev["id"], dev["user_id"]
    await db.devices.update_one({"id": device_id}, {"$set": {"last_seen": iso(), "info": hello.get("info", {}),
                                                             "agent_version": hello.get("version"),
                                                             "plugins": hello.get("plugins", [])}})
    await hub.attach(device_id, user_id, ws)
    st = await db.user_state.find_one({"user_id": user_id})
    await ws.send_json({"type": "welcome", "name": dev["name"], "stopped": bool(st and st.get("stopped"))})
    try:
        while True:
            msg = json.loads(await ws.receive_text())
            t = msg.get("type")
            if t == "result":
                hub.resolve(msg)
            elif t == "heartbeat":
                await db.devices.update_one({"id": device_id}, {"$set": {"last_seen": iso(), "stats": msg.get("stats", {})}})
                await users.send(user_id, {"type": "stats", "device_id": device_id, "stats": msg.get("stats", {})})
            elif t == "frame" and hub.frame_handler:
                await hub.frame_handler(device_id, msg)
            elif t == "event" and hub.event_handler:
                await hub.event_handler(user_id, device_id, msg)
    except (WebSocketDisconnect, RuntimeError, json.JSONDecodeError):
        pass
    finally:
        await hub.detach(device_id, ws)


@router.websocket("/ws")
async def user_ws(ws: WebSocket, token: str = ""):
    await ws.accept()
    try:
        user_id = verify_session_token(token)["sub"]
    except Exception:
        await ws.close(code=4001)
        return
    users.add(user_id, ws)
    try:
        while True:
            await ws.receive_text()
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        users.remove(user_id, ws)
