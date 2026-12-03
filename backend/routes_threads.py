import asyncio

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ai import CHAT_TASKS, run_chat_task
from core import db, iso, new_id, uid

router = APIRouter(prefix="/api")


async def thread_for(user_id, title, project_id=None):
    t = await db.threads.find_one({"user_id": user_id, "title": title, "project_id": project_id, "archived": False})
    if t:
        return t["id"]
    doc = {"id": new_id(), "user_id": user_id, "title": title[:80], "project_id": project_id, "archived": False,
           "created_at": iso(), "updated_at": iso()}
    await db.threads.insert_one(doc)
    return doc["id"]


async def own_thread(user_id, tid):
    t = await db.threads.find_one({"id": tid, "user_id": user_id}, {"_id": 0})
    if not t:
        raise HTTPException(404, "Hilo no encontrado")
    return t


# ---------- Projects ----------
class ProjectIn(BaseModel):
    name: str


class ProjectPatch(BaseModel):
    name: str | None = None
    archived: bool | None = None


@router.get("/projects")
async def projects(user_id: str = Depends(uid)):
    return await db.projects.find({"user_id": user_id}, {"_id": 0}).sort("created_at", -1).to_list(200)


@router.post("/projects")
async def create_project(body: ProjectIn, user_id: str = Depends(uid)):
    if not body.name.strip():
        raise HTTPException(400, "Pon un nombre")
    doc = {"id": new_id(), "user_id": user_id, "name": body.name.strip()[:80], "archived": False, "created_at": iso()}
    await db.projects.insert_one(dict(doc))
    return doc


@router.patch("/projects/{pid}")
async def patch_project(pid: str, body: ProjectPatch, user_id: str = Depends(uid)):
    upd = {k: v for k, v in body.model_dump().items() if v is not None}
    if "name" in upd:
        upd["name"] = upd["name"].strip()[:80]
        if not upd["name"]:
            raise HTTPException(400, "Pon un nombre")
    res = await db.projects.update_one({"id": pid, "user_id": user_id}, {"$set": upd})
    if not res.matched_count:
        raise HTTPException(404, "Proyecto no encontrado")
    return await db.projects.find_one({"id": pid}, {"_id": 0})


@router.delete("/projects/{pid}")
async def delete_project(pid: str, user_id: str = Depends(uid)):
    if not (await db.projects.delete_one({"id": pid, "user_id": user_id})).deleted_count:
        raise HTTPException(404, "Proyecto no encontrado")
    tids = [t["id"] async for t in db.threads.find({"user_id": user_id, "project_id": pid}, {"id": 1})]
    await db.chat_messages.delete_many({"user_id": user_id, "thread_id": {"$in": tids}})
    await db.threads.delete_many({"user_id": user_id, "project_id": pid})
    return {"ok": True, "deleted_threads": len(tids)}


# ---------- Threads ----------
class ThreadPatch(BaseModel):
    title: str | None = None
    project_id: str | None = None
    archived: bool | None = None
    move: bool = False  # true: project_id se aplica aunque sea null (Sin proyecto)


@router.get("/threads")
async def threads(user_id: str = Depends(uid)):
    if await db.chat_messages.find_one({"user_id": user_id, "thread_id": {"$exists": False}}):
        tid = await thread_for(user_id, "Conversación anterior")
        await db.chat_messages.update_many({"user_id": user_id, "thread_id": {"$exists": False}}, {"$set": {"thread_id": tid}})
    return await db.threads.find({"user_id": user_id}, {"_id": 0}).sort("updated_at", -1).to_list(500)


class ThreadIn(BaseModel):
    name: str | None = None
    project_id: str | None = None


@router.post("/threads")
async def new_thread(body: ThreadIn, user_id: str = Depends(uid)):
    if body.project_id and not await db.projects.find_one({"id": body.project_id, "user_id": user_id}):
        raise HTTPException(400, "Proyecto no encontrado")
    doc = {"id": new_id(), "user_id": user_id, "title": (body.name or "Nuevo hilo")[:80], "project_id": body.project_id,
           "archived": False, "created_at": iso(), "updated_at": iso()}
    await db.threads.insert_one(dict(doc))
    return doc


@router.patch("/threads/{tid}")
async def patch_thread(tid: str, body: ThreadPatch, user_id: str = Depends(uid)):
    await own_thread(user_id, tid)
    upd = {k: v for k, v in body.model_dump(exclude={"move", "project_id"}).items() if v is not None}
    if body.move:
        if body.project_id and not await db.projects.find_one({"id": body.project_id, "user_id": user_id}):
            raise HTTPException(400, "Proyecto no encontrado")
        upd["project_id"] = body.project_id
    await db.threads.update_one({"id": tid}, {"$set": upd})
    return await own_thread(user_id, tid)


@router.delete("/threads/{tid}")
async def delete_thread(tid: str, user_id: str = Depends(uid)):
    await own_thread(user_id, tid)
    await db.chat_messages.delete_many({"user_id": user_id, "thread_id": tid})
    await db.threads.delete_one({"id": tid, "user_id": user_id})
    return {"ok": True}


# ---------- Chat ----------
class ChatIn(BaseModel):
    text: str
    thread_id: str | None = None
    attachments: list[str] = []


@router.post("/chat")
async def chat(body: ChatIn, user_id: str = Depends(uid)):
    if not body.text.strip() and not body.attachments:
        raise HTTPException(400, "Mensaje vacío")
    text = body.text.strip() or "Revisa los archivos adjuntos."
    if body.thread_id:
        await own_thread(user_id, body.thread_id)
        thread_id = body.thread_id
    else:
        thread_id = (await new_thread(ThreadIn(name=text[:60]), user_id))["id"]
    files = await db.cloud.find({"user_id": user_id, "id": {"$in": body.attachments}, "is_deleted": False},
                                {"_id": 0, "id": 1, "name": 1, "size": 1, "content_type": 1}).to_list(10)
    task_id = new_id()
    await db.chat_messages.insert_one({"id": new_id(), "user_id": user_id, "role": "user", "content": text, "attachments": files,
                                       "task_id": task_id, "thread_id": thread_id, "created_at": iso()})
    CHAT_TASKS[task_id] = asyncio.create_task(run_chat_task(user_id, task_id, text, thread_id, [f["id"] for f in files]))
    return {"task_id": task_id, "thread_id": thread_id}


@router.get("/chat/messages")
async def chat_messages(thread_id: str, user_id: str = Depends(uid)):
    msgs = await db.chat_messages.find({"user_id": user_id, "thread_id": thread_id}, {"_id": 0}).sort("created_at", -1).to_list(100)
    return list(reversed(msgs))


# ---------- Voice settings ----------
class VoiceIn(BaseModel):
    wake_phrase: str = "hola krai"
    speak_replies: bool = True


@router.get("/voice-settings")
async def voice_get(user_id: str = Depends(uid)):
    s = await db.ai_settings.find_one({"user_id": user_id}) or {}
    return s.get("voice") or VoiceIn().model_dump()


@router.put("/voice-settings")
async def voice_put(body: VoiceIn, user_id: str = Depends(uid)):
    if len(body.wake_phrase.strip()) < 3:
        raise HTTPException(400, "La frase es demasiado corta")
    v = {"wake_phrase": body.wake_phrase.strip().lower(), "speak_replies": body.speak_replies}
    await db.ai_settings.update_one({"user_id": user_id}, {"$set": {"voice": v}}, upsert=True)
    return v
