import asyncio
import sys
from contextlib import suppress
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import os  # noqa: E402

from fastapi import FastAPI  # noqa: E402
from pymongo import ASCENDING, DESCENDING, IndexModel  # noqa: E402
from starlette.middleware.cors import CORSMiddleware  # noqa: E402

from clerk_auth import clerk_router  # noqa: E402
from core import client, db, init_storage, log  # noqa: E402
from hub import hub  # noqa: E402
from routes_control import router as control_router  # noqa: E402
from routes_devices import router as devices_router  # noqa: E402
from routes_schedules import router as schedules_router, scheduler_loop  # noqa: E402
from routes_skills import router as skills_router  # noqa: E402
from routes_extra import router as extra_router  # noqa: E402
from routes_engines import router as engines_router  # noqa: E402
from routes_nearby import router as nearby_router  # noqa: E402
from routes_remote import on_frame, router as remote_router  # noqa: E402
from routes_threads import router as threads_router  # noqa: E402
from runner import cleanup_after_restart, on_agent_event  # noqa: E402

INDEXES: dict[str, list[IndexModel]] = {
    "devices": [IndexModel([("id", ASCENDING)], unique=True), IndexModel([("user_id", ASCENDING)])],
    "pairing_codes": [IndexModel([("code", ASCENDING), ("used", ASCENDING)])],
    "commands": [IndexModel([("id", ASCENDING)], unique=True),
                 IndexModel([("user_id", ASCENDING), ("request_id", ASCENDING)], unique=True,
                            partialFilterExpression={"request_id": {"$type": "string"}})],
    "activity": [IndexModel([("user_id", ASCENDING), ("at", DESCENDING)])],
    "notices": [IndexModel([("user_id", ASCENDING), ("at", DESCENDING)])],
    "confirmations": [IndexModel([("id", ASCENDING)], unique=True), IndexModel([("user_id", ASCENDING), ("status", ASCENDING)])],
    "skills": [IndexModel([("id", ASCENDING)], unique=True), IndexModel([("user_id", ASCENDING), ("updated_at", DESCENDING)])],
    "skill_versions": [IndexModel([("skill_id", ASCENDING), ("version", DESCENDING)])],
    "runs": [IndexModel([("id", ASCENDING)], unique=True), IndexModel([("user_id", ASCENDING), ("started_at", DESCENDING)])],
    "schedules": [IndexModel([("id", ASCENDING)], unique=True), IndexModel([("enabled", ASCENDING), ("next_run", ASCENDING)])],
    "screenshots": [IndexModel([("id", ASCENDING)], unique=True), IndexModel([("user_id", ASCENDING), ("at", DESCENDING)])],
    "transfers": [IndexModel([("id", ASCENDING)], unique=True), IndexModel([("user_id", ASCENDING), ("created_at", DESCENDING)])],
    "chat_messages": [IndexModel([("user_id", ASCENDING), ("thread_id", ASCENDING), ("created_at", DESCENDING)])],
    "memory": [IndexModel([("user_id", ASCENDING), ("at", DESCENDING)])],
    "user_state": [IndexModel([("user_id", ASCENDING)], unique=True)],
    "cloud": [IndexModel([("user_id", ASCENDING), ("folder", ASCENDING), ("is_deleted", ASCENDING)])],
    "clipboard": [IndexModel([("user_id", ASCENDING), ("created_at", DESCENDING)])],
    "credentials": [IndexModel([("user_id", ASCENDING), ("id", ASCENDING)])],
    "ai_settings": [IndexModel([("user_id", ASCENDING)], unique=True)],
    "network_scans": [IndexModel([("user_id", ASCENDING), ("device_id", ASCENDING)], unique=True)],
    "alexa": [IndexModel([("user_id", ASCENDING)], unique=True), IndexModel([("token_hash", ASCENDING)])],
    "threads": [IndexModel([("user_id", ASCENDING), ("updated_at", DESCENDING)]), IndexModel([("id", ASCENDING)], unique=True)],
    "projects": [IndexModel([("user_id", ASCENDING)]), IndexModel([("id", ASCENDING)], unique=True)],
    "cron_runs": [IndexModel([("run_id", ASCENDING)], unique=True)],
}


async def ensure_indexes() -> None:
    for collection, models in INDEXES.items():
        for model in models:
            try:
                await db[collection].create_indexes([model])
            except Exception as exc:
                log.error("ensure_indexes(%s): %s", collection, exc)


app = FastAPI(title="KRAI Central")
for r in (clerk_router, devices_router, control_router, skills_router, schedules_router, extra_router, engines_router, nearby_router, remote_router, threads_router):
    app.include_router(r)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/")
async def root():
    return {"app": "KRAI Central", "ok": True}


@app.on_event("startup")
async def startup():
    hub.event_handler = on_agent_event
    hub.frame_handler = on_frame
    await cleanup_after_restart()
    app.state.index_task = asyncio.create_task(ensure_indexes())
    app.state.scheduler = asyncio.create_task(scheduler_loop())
    try:
        init_storage()
    except Exception as e:
        log.error("Storage init failed: %s", e)


@app.on_event("shutdown")
async def shutdown():
    for t in (app.state.index_task, app.state.scheduler):
        t.cancel()
        with suppress(asyncio.CancelledError):
            await t
    client.close()
