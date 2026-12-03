import asyncio

from fastapi import WebSocket
from pymongo.errors import DuplicateKeyError

from core import db, iso, is_stopped, log_activity, new_id, users

QUIET = {"read_chunk", "write_chunk", "file_hash", "sys_info", "screenshot", "list_dir", "list_processes"}


class AgentOffline(Exception):
    pass


class CommandError(Exception):
    def __init__(self, msg, code=None):
        super().__init__(msg)
        self.code = code


class AgentHub:
    """Live Windows-agent connections. The agent dials out, so no router ports are needed."""

    def __init__(self):
        self.conns: dict[str, dict] = {}
        self.pending: dict[str, asyncio.Future] = {}
        self.event_handler = None
        self.frame_handler = None

    def online(self, device_id) -> bool:
        return device_id in self.conns

    async def attach(self, device_id, user_id, ws: WebSocket):
        old = self.conns.get(device_id)
        if old:
            try:
                await old["ws"].close()
            except Exception:
                pass
        self.conns[device_id] = {"ws": ws, "user_id": user_id}
        await users.send(user_id, {"type": "device", "device_id": device_id, "online": True})

    async def detach(self, device_id, ws):
        conn = self.conns.get(device_id)
        if conn and conn["ws"] is ws:
            self.conns.pop(device_id, None)
            await db.devices.update_one({"id": device_id}, {"$set": {"last_seen": iso()}})
            await users.send(conn["user_id"], {"type": "device", "device_id": device_id, "online": False})

    async def kick(self, device_id):
        conn = self.conns.pop(device_id, None)
        if conn:
            try:
                await conn["ws"].close(code=4003)
            except Exception:
                pass

    async def send_command(self, user_id, device_id, action, params=None, timeout=60, request_id=None, source="manual", redact=False):
        if await is_stopped(user_id):
            raise CommandError("Parada de emergencia activa. Pulsa Reanudar para continuar.", "stopped")
        if request_id:
            prev = await db.commands.find_one({"user_id": user_id, "request_id": request_id})
            if prev:
                if prev["status"] == "ok":
                    return {**(prev.get("result") or {}), "duplicate": True}
                raise CommandError("Orden duplicada: ya se recibió y no se ejecuta otra vez.", "duplicate")
        conn = self.conns.get(device_id)
        if not conn or conn["user_id"] != user_id:
            raise AgentOffline("El PC no está conectado.")
        cid = new_id()
        cmd = {"id": cid, "user_id": user_id, "device_id": device_id, "action": action, "params": {"text": "***"} if redact else (params or {}),
               "request_id": request_id, "source": source, "status": "sent", "created_at": iso()}
        try:
            await db.commands.insert_one(dict(cmd))
        except DuplicateKeyError:
            raise CommandError("Orden duplicada: ya se recibió y no se ejecuta otra vez.", "duplicate")
        fut = asyncio.get_event_loop().create_future()
        self.pending[cid] = fut
        try:
            await conn["ws"].send_json({"type": "command", "id": cid, "action": action, "params": params or {}, "timeout": timeout})
            msg = await asyncio.wait_for(fut, timeout + 5)
        except asyncio.TimeoutError:
            await db.commands.update_one({"id": cid}, {"$set": {"status": "timeout"}})
            raise CommandError(f"El PC no respondió a tiempo ({action}).", "timeout")
        except (RuntimeError, ConnectionError):
            raise AgentOffline("Se perdió la conexión con el PC.")
        finally:
            self.pending.pop(cid, None)
        ok = bool(msg.get("ok"))
        data = msg.get("data") or {}
        stored = {k: v for k, v in data.items() if k not in ("image", "data")} if isinstance(data, dict) else {}
        await db.commands.update_one({"id": cid}, {"$set": {"status": "ok" if ok else "error", "result": stored,
                                                            "error": msg.get("error"), "done_at": iso()}})
        if action not in QUIET or (not ok and source != "final"):
            await log_activity(user_id, "command", f"{action}", "***" if redact else str(params or {})[:300], device_id,
                               "ok" if ok else "failed", {"source": source, "error": msg.get("error")})
        if not ok:
            raise CommandError(msg.get("error") or "Error en el PC", msg.get("code"))
        return data

    def resolve(self, msg):
        fut = self.pending.get(msg.get("id"))
        if fut and not fut.done():
            fut.set_result(msg)  # late or repeated answers are ignored

    async def send_control(self, user_id, payload: dict, device_id=None):
        for did, conn in list(self.conns.items()):
            if conn["user_id"] == user_id and (device_id is None or did == device_id):
                try:
                    await conn["ws"].send_json(payload)
                except Exception:
                    pass


hub = AgentHub()
