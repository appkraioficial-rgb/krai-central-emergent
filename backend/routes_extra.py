import base64
import re
from urllib.parse import quote
import hashlib
import os

from cryptography.fernet import Fernet
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from core import APP_NAME, _get, _put, db, iso, log_activity, new_id, notify, uid, users
from hub import AgentOffline, CommandError, hub
from routes_control import CHUNK, run_cmd
from routes_devices import own_device

router = APIRouter(prefix="/api")
MAX_UPLOAD = 200 * 1024 * 1024
_fernet = Fernet(os.environ["CREDENTIALS_KEY"].encode())


# ---------- Mi nube ----------
async def ensure_folders(user_id, folder):
    parts = [p for p in folder.split("/") if p]
    for i, name in enumerate(parts):
        parent = "/" + "/".join(parts[:i]) if i else "/"
        await db.cloud.update_one({"user_id": user_id, "kind": "folder", "folder": parent, "name": name, "is_deleted": False},
                                  {"$setOnInsert": {"id": new_id(), "created_at": iso()}}, upsert=True)


async def store_cloud_file(user_id, name, data: bytes, ctype, folder="/", source="upload"):
    await ensure_folders(user_id, folder)
    fid = new_id()
    ext = name.rsplit(".", 1)[-1] if "." in name else "bin"
    res = await run_in_threadpool(_put, f"{APP_NAME}/cloud/{user_id}/{fid}.{ext}", data, ctype or "application/octet-stream")
    doc = {"id": fid, "user_id": user_id, "kind": "file", "name": name, "folder": folder, "size": len(data),
           "content_type": ctype, "storage_path": res["path"], "sha256": hashlib.sha256(data).hexdigest(),
           "source": source, "is_deleted": False, "created_at": iso()}
    await db.cloud.insert_one(dict(doc))
    doc.pop("storage_path")
    return doc


async def own_cloud(user_id, fid):
    f = await db.cloud.find_one({"id": fid, "user_id": user_id, "is_deleted": False})
    if not f:
        raise HTTPException(404, "Archivo no encontrado")
    return f


@router.get("/cloud")
async def list_cloud(folder: str = "/", user_id: str = Depends(uid)):
    return await db.cloud.find({"user_id": user_id, "folder": folder, "is_deleted": False},
                               {"_id": 0, "storage_path": 0}).sort([("kind", -1), ("name", 1)]).to_list(1000)


@router.post("/cloud/upload")
async def upload_cloud(file: UploadFile = File(...), folder: str = Form("/"), user_id: str = Depends(uid)):
    data = await file.read()
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "Archivo demasiado grande (máx. 200 MB)")
    return await store_cloud_file(user_id, file.filename or "archivo", data, file.content_type, folder)


class FolderIn(BaseModel):
    name: str
    folder: str = "/"


@router.post("/cloud/folder")
async def new_folder(body: FolderIn, user_id: str = Depends(uid)):
    name = body.name.strip("/ ") or "Carpeta"
    if "/" in name:
        raise HTTPException(400, "El nombre no puede contener /")
    await ensure_folders(user_id, body.folder)
    doc = {"id": new_id(), "user_id": user_id, "kind": "folder", "name": name,
           "folder": body.folder, "is_deleted": False, "created_at": iso()}
    await db.cloud.insert_one(dict(doc))
    doc.pop("_id", None)
    return doc


@router.get("/cloud/{fid}/download")
async def download_cloud(fid: str, user_id: str = Depends(uid)):
    f = await own_cloud(user_id, fid)
    data, _ = await run_in_threadpool(_get, f["storage_path"])
    ascii_name = f["name"].encode("ascii", "ignore").decode().replace('"', "") or "archivo"
    return Response(data, media_type=f.get("content_type") or "application/octet-stream",
                    headers={"Content-Disposition": f"inline; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(f['name'])}"})


@router.delete("/cloud/{fid}")
async def delete_cloud(fid: str, user_id: str = Depends(uid)):
    f = await own_cloud(user_id, fid)
    stamp = {"$set": {"is_deleted": True, "deleted_at": iso()}}
    await db.cloud.update_one({"id": fid}, stamp)
    if f["kind"] == "folder":
        path = (f["folder"].rstrip("/") + "/" + f["name"])
        await db.cloud.update_many({"user_id": user_id, "is_deleted": False,
                                    "folder": {"$regex": f"^{re.escape(path)}(/|$)"}}, stamp)
    return {"ok": True}


class ToPcIn(BaseModel):
    device_id: str
    path: str


async def _push_to_pc(user_id, f, device_id, path):
    data, _ = await run_in_threadpool(_get, f["storage_path"])
    sha = hashlib.sha256(data).hexdigest()
    for off in range(0, max(len(data), 1), CHUNK):
        await hub.send_command(user_id, device_id, "write_chunk", {"path": path, "offset": off, "truncate": off == 0, "temp": True,
                               "data": base64.b64encode(data[off:off + CHUNK]).decode()}, 60, source="cloud")
    await hub.send_command(user_id, device_id, "finalize_file", {"path": path, "sha256": sha}, 300, source="cloud")


async def _bg_push(user_id, f, device_id, path):
    try:
        await _push_to_pc(user_id, f, device_id, path)
        await notify(user_id, "success", "Archivo enviado al PC", path)
        await log_activity(user_id, "transfer", "Nube → PC", f"{f['name']} → {path}", device_id)
    except (AgentOffline, CommandError) as e:
        await notify(user_id, "error", "No se pudo enviar al PC", str(e))


@router.post("/cloud/{fid}/to-pc")
async def cloud_to_pc(fid: str, body: ToPcIn, bg: BackgroundTasks, user_id: str = Depends(uid)):
    f = await own_cloud(user_id, fid)
    await own_device(user_id, body.device_id)
    if not hub.online(body.device_id):
        raise HTTPException(409, "El PC no está conectado")
    path = body.path.rstrip("\\/") + ("\\" if "\\" in body.path or ":" in body.path else "/") + f["name"]
    bg.add_task(_bg_push, user_id, f, body.device_id, path)
    return {"ok": True, "path": path}


@router.post("/cloud/from-pc")
async def pc_to_cloud(body: ToPcIn, user_id: str = Depends(uid)):
    await own_device(user_id, body.device_id)
    st = await run_cmd(user_id, body.device_id, "file_hash", {"path": body.path}, timeout=300)
    if st["size"] > MAX_UPLOAD:
        raise HTTPException(413, "Archivo demasiado grande (máx. 200 MB)")
    buf, off = bytearray(), 0
    while True:
        ch = await run_cmd(user_id, body.device_id, "read_chunk", {"path": body.path, "offset": off, "size": CHUNK})
        raw = base64.b64decode(ch["data"])
        buf += raw
        off += len(raw)
        if ch.get("eof") or not raw:
            break
    if hashlib.sha256(buf).hexdigest() != st["sha256"]:
        raise HTTPException(502, "El archivo no llegó completo")
    name = body.path.replace("\\", "/").rsplit("/", 1)[-1]
    return await store_cloud_file(user_id, name, bytes(buf), "application/octet-stream", "/", "pc")


# ---------- Portapapeles ----------
class ClipIn(BaseModel):
    text: str


def _clip_kind(t: str) -> str:
    return "link" if t.strip().startswith(("http://", "https://")) and " " not in t.strip() else "text"


async def _add_clip(user_id, doc):
    doc = {"id": new_id(), "user_id": user_id, "created_at": iso(), **doc}
    await db.clipboard.insert_one(dict(doc))
    doc.pop("_id", None)
    await users.send(user_id, {"type": "clipboard", "item": doc})
    return doc


@router.get("/clipboard")
async def list_clips(user_id: str = Depends(uid)):
    return await db.clipboard.find({"user_id": user_id}, {"_id": 0}).sort("created_at", -1).to_list(50)


@router.post("/clipboard")
async def add_clip(body: ClipIn, user_id: str = Depends(uid)):
    if not body.text.strip():
        raise HTTPException(400, "Vacío")
    return await _add_clip(user_id, {"kind": _clip_kind(body.text), "text": body.text[:20000], "source": "web"})


@router.post("/clipboard/image")
async def add_clip_image(file: UploadFile = File(...), user_id: str = Depends(uid)):
    data = await file.read()
    f = await store_cloud_file(user_id, file.filename or "imagen.png", data, file.content_type or "image/png", "/Portapapeles", "clipboard")
    return await _add_clip(user_id, {"kind": "image", "file_id": f["id"], "text": f["name"], "source": "web"})


@router.delete("/clipboard/{cid}")
async def del_clip(cid: str, user_id: str = Depends(uid)):
    await db.clipboard.delete_one({"id": cid, "user_id": user_id})
    return {"ok": True}


class DeviceOnly(BaseModel):
    device_id: str


@router.post("/clipboard/{cid}/to-pc")
async def clip_to_pc(cid: str, body: DeviceOnly, user_id: str = Depends(uid)):
    c = await db.clipboard.find_one({"id": cid, "user_id": user_id})
    if not c or c["kind"] == "image":
        raise HTTPException(400, "Solo texto o enlaces se pegan en el portapapeles del PC")
    await own_device(user_id, body.device_id)
    await run_cmd(user_id, body.device_id, "set_clipboard", {"text": c["text"]})
    return {"ok": True}


@router.post("/clipboard/from-pc")
async def clip_from_pc(body: DeviceOnly, user_id: str = Depends(uid)):
    dev = await own_device(user_id, body.device_id)
    data = await run_cmd(user_id, body.device_id, "get_clipboard", {})
    if not (data.get("text") or "").strip():
        raise HTTPException(400, "El portapapeles del PC está vacío")
    return await _add_clip(user_id, {"kind": _clip_kind(data["text"]), "text": data["text"][:20000], "source": dev["name"]})


# ---------- Credenciales ----------
class CredIn(BaseModel):
    name: str
    site: str = ""
    username: str = ""
    password: str = ""
    notes: str = ""


def _public_cred(c):
    return {k: c.get(k) for k in ("id", "name", "site", "username", "notes", "created_at", "last_used_at")} | {"has_password": bool(c.get("secret"))}


@router.get("/credentials")
async def list_creds(user_id: str = Depends(uid)):
    return [_public_cred(c) for c in await db.credentials.find({"user_id": user_id}).sort("name", 1).to_list(300)]


@router.post("/credentials")
async def add_cred(body: CredIn, user_id: str = Depends(uid)):
    doc = {"id": new_id(), "user_id": user_id, "name": body.name, "site": body.site, "username": body.username,
           "notes": body.notes, "secret": _fernet.encrypt(body.password.encode()).decode() if body.password else "", "created_at": iso()}
    await db.credentials.insert_one(dict(doc))
    await log_activity(user_id, "security", "Credencial guardada", body.name)
    return _public_cred(doc)


@router.put("/credentials/{cid}")
async def edit_cred(cid: str, body: CredIn, user_id: str = Depends(uid)):
    upd = {"name": body.name, "site": body.site, "username": body.username, "notes": body.notes}
    if body.password:
        upd["secret"] = _fernet.encrypt(body.password.encode()).decode()
    res = await db.credentials.update_one({"id": cid, "user_id": user_id}, {"$set": upd})
    if not res.matched_count:
        raise HTTPException(404, "Credencial no encontrada")
    return _public_cred(await db.credentials.find_one({"id": cid}))


@router.delete("/credentials/{cid}")
async def del_cred(cid: str, user_id: str = Depends(uid)):
    await db.credentials.delete_one({"id": cid, "user_id": user_id})
    await log_activity(user_id, "security", "Credencial borrada", cid)
    return {"ok": True}


def reveal_secret(c) -> str:
    return _fernet.decrypt(c["secret"].encode()).decode() if c.get("secret") else ""
