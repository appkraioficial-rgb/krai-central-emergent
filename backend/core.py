import asyncio
import base64
import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv
from fastapi import Depends, WebSocket
from motor.motor_asyncio import AsyncIOMotorClient
from starlette.concurrency import run_in_threadpool

load_dotenv(Path(__file__).parent / ".env")

try:
    from backend.clerk_auth import require_user
except ModuleNotFoundError:
    from clerk_auth import require_user

log = logging.getLogger("krai")
client = AsyncIOMotorClient(os.environ["MONGO_URL"])
db = client[os.environ["DB_NAME"]]
EMERGENT_KEY = os.environ["EMERGENT_LLM_KEY"]
APP_NAME = "krai-central"
AI_MODEL = ("anthropic", "claude-sonnet-4-6")

# Actions that always need the user's explicit approval when the agent decides them.
DANGEROUS = {"delete", "run_command", "install", "send_external"}


def now() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime | None = None) -> str:
    return (dt or now()).isoformat()


def new_id() -> str:
    return uuid.uuid4().hex


def uid(user: dict = Depends(require_user)) -> str:
    return user["user_id"]


def clean(doc: dict | None) -> dict | None:
    if doc:
        doc.pop("_id", None)
    return doc


class UserHub:
    """Browser/mobile live connections per account."""

    def __init__(self):
        self.conns: dict[str, set[WebSocket]] = {}

    def add(self, user_id: str, ws: WebSocket):
        self.conns.setdefault(user_id, set()).add(ws)

    def remove(self, user_id: str, ws: WebSocket):
        self.conns.get(user_id, set()).discard(ws)

    async def send(self, user_id: str, event: dict):
        for ws in list(self.conns.get(user_id, set())):
            try:
                await ws.send_json(event)
            except Exception:
                self.remove(user_id, ws)


users = UserHub()


async def log_activity(user_id, kind, title, detail="", device_id=None, status="ok", extra=None):
    doc = {"id": new_id(), "user_id": user_id, "kind": kind, "title": title, "detail": str(detail)[:2000],
           "device_id": device_id, "status": status, "extra": extra or {}, "at": iso()}
    await db.activity.insert_one(dict(doc))
    await users.send(user_id, {"type": "activity", "item": doc})


async def notify(user_id, level, title, body="", link=None):
    doc = {"id": new_id(), "user_id": user_id, "level": level, "title": title, "body": body,
           "link": link, "read": False, "at": iso()}
    await db.notices.insert_one(dict(doc))
    await users.send(user_id, {"type": "notice", "item": doc})


async def is_stopped(user_id: str) -> bool:
    st = await db.user_state.find_one({"user_id": user_id})
    return bool(st and st.get("stopped"))


# ---------- Confirmations ----------
_conf_waiters: dict[str, asyncio.Future] = {}


async def request_confirmation(user_id, action, params, device_id, reason, context="") -> bool:
    cid = new_id()
    doc = {"id": cid, "user_id": user_id, "action": action, "params": params, "device_id": device_id,
           "reason": reason, "context": context, "status": "pending", "created_at": iso()}
    await db.confirmations.insert_one(dict(doc))
    fut = asyncio.get_event_loop().create_future()
    _conf_waiters[cid] = fut
    await users.send(user_id, {"type": "confirmation", "item": doc})
    await notify(user_id, "warning", "Confirmación necesaria", f"{action}: {reason}", "/actividad")
    try:
        return await asyncio.wait_for(fut, 600)
    except asyncio.TimeoutError:
        await db.confirmations.update_one({"id": cid}, {"$set": {"status": "expired"}})
        return False
    finally:
        _conf_waiters.pop(cid, None)


async def resolve_confirmation(user_id, cid, approve: bool) -> bool:
    res = await db.confirmations.update_one({"id": cid, "user_id": user_id, "status": "pending"},
                                            {"$set": {"status": "approved" if approve else "rejected", "resolved_at": iso()}})
    if res.modified_count == 0:
        return False
    fut = _conf_waiters.get(cid)
    if fut and not fut.done():
        fut.set_result(approve)
    await log_activity(user_id, "security", "Confirmación " + ("aprobada" if approve else "rechazada"), cid)
    await users.send(user_id, {"type": "confirmation_resolved", "id": cid, "approve": approve})
    return True


async def cancel_all_confirmations(user_id):
    async for c in db.confirmations.find({"user_id": user_id, "status": "pending"}):
        await resolve_confirmation(user_id, c["id"], False)


# ---------- Object storage (screenshots) ----------
_STORAGE_BASE = (os.environ.get("INTEGRATION_PROXY_URL") or "").strip() or "https://integrations.emergentagent.com"
STORAGE_URL = _STORAGE_BASE.rstrip("/") + "/objstore/api/v1/storage"
_storage_key = None


def init_storage(force=False):
    global _storage_key
    if _storage_key and not force:
        return _storage_key
    r = requests.post(f"{STORAGE_URL}/init", json={"emergent_key": EMERGENT_KEY}, timeout=30)
    r.raise_for_status()
    _storage_key = r.json()["storage_key"]
    return _storage_key


def _put(path, data, ctype):
    for attempt in range(2):
        r = requests.put(f"{STORAGE_URL}/objects/{path}", headers={"X-Storage-Key": init_storage(attempt > 0),
                         "Content-Type": ctype}, data=data, timeout=120)
        if r.status_code != 404:
            break
    r.raise_for_status()
    return r.json()


def _get(path):
    for attempt in range(2):
        r = requests.get(f"{STORAGE_URL}/objects/{path}", headers={"X-Storage-Key": init_storage(attempt > 0)}, timeout=60)
        if r.status_code != 404:
            break
    r.raise_for_status()
    return r.content, r.headers.get("Content-Type", "image/jpeg")


async def save_screenshot(user_id, b64: str, device_id, source="manual", ref=None) -> str:
    sid = new_id()
    result = await run_in_threadpool(_put, f"{APP_NAME}/shots/{user_id}/{sid}.jpg", base64.b64decode(b64), "image/jpeg")
    await db.screenshots.insert_one({"id": sid, "user_id": user_id, "device_id": device_id, "source": source,
                                     "ref": ref, "storage_path": result["path"], "is_deleted": False, "at": iso()})
    return sid


async def load_screenshot(user_id, sid):
    rec = await db.screenshots.find_one({"id": sid, "user_id": user_id, "is_deleted": False})
    if not rec:
        return None
    data, _ = await run_in_threadpool(_get, rec["storage_path"])
    return data
