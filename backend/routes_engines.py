import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from core import AI_MODEL, EMERGENT_KEY, db, iso, log_activity, uid
from routes_devices import own_device
from routes_extra import _fernet

router = APIRouter(prefix="/api")

CATALOG = {
    "anthropic": {"label": "Anthropic Claude", "models": ["claude-sonnet-4-6", "claude-opus-4-7", "claude-sonnet-5-5", "claude-haiku-4-5-20251001"]},
    "openai": {"label": "OpenAI", "models": ["gpt-5.6-luna", "gpt-5.6-terra", "gpt-5.4", "gpt-5.4-mini"]},
    "gemini": {"label": "Google Gemini", "models": ["gemini-3.1-pro-preview", "gemini-3-flash-preview"]},
}
DEFAULT = {"provider": AI_MODEL[0], "model": AI_MODEL[1], "key_source": "emergent"}


async def get_settings(user_id) -> dict:
    return await db.ai_settings.find_one({"user_id": user_id}, {"_id": 0}) or {"user_id": user_id}


async def resolve_engine(user_id, allow_local=True) -> dict:
    """Engine used by the agent. Local engines can't see screens, so vision/teach fall back to the default."""
    s = await get_settings(user_id)
    active = s.get("active") or DEFAULT
    if active["provider"] == "local":
        return active if allow_local else {**DEFAULT, "api_key": EMERGENT_KEY}
    key = EMERGENT_KEY
    if active.get("key_source") == "own":
        enc = (s.get("own_keys") or {}).get(active["provider"])
        if not enc:
            raise HTTPException(400, "Falta tu clave propia para este proveedor")
        key = _fernet.decrypt(enc.encode()).decode()
    return {**active, "api_key": key}


@router.get("/engines")
async def engines(user_id: str = Depends(uid)):
    s = await get_settings(user_id)
    return {"catalog": CATALOG, "active": s.get("active") or DEFAULT,
            "own_keys": {p: bool((s.get("own_keys") or {}).get(p)) for p in CATALOG},
            "local_models": s.get("local_models", []), "default": DEFAULT}


class ActiveIn(BaseModel):
    provider: str
    model: str
    key_source: str = "emergent"
    device_id: str | None = None
    server: str | None = None


def _validate(body: ActiveIn, s: dict):
    if body.provider == "local":
        if not any(m["device_id"] == body.device_id and m["name"] == body.model for m in s.get("local_models", [])):
            raise HTTPException(400, "Detecta primero ese modelo en tu PC")
        return
    if body.provider not in CATALOG or body.model not in CATALOG[body.provider]["models"]:
        raise HTTPException(400, "Motor no disponible")
    if body.key_source == "own" and not (s.get("own_keys") or {}).get(body.provider):
        raise HTTPException(400, "Guarda primero tu clave para este proveedor")


@router.put("/engines/active")
async def set_active(body: ActiveIn, user_id: str = Depends(uid)):
    s = await get_settings(user_id)
    _validate(body, s)
    active = body.model_dump()
    await db.ai_settings.update_one({"user_id": user_id}, {"$set": {"active": active, "updated_at": iso()}}, upsert=True)
    await log_activity(user_id, "agent", "Motor IA cambiado", f"{body.provider} · {body.model}")
    return active


class KeyIn(BaseModel):
    provider: str
    api_key: str


@router.put("/engines/keys")
async def set_key(body: KeyIn, user_id: str = Depends(uid)):
    if body.provider not in CATALOG or len(body.api_key.strip()) < 10:
        raise HTTPException(400, "Clave no válida")
    await db.ai_settings.update_one({"user_id": user_id}, {"$set": {f"own_keys.{body.provider}": _fernet.encrypt(body.api_key.strip().encode()).decode()}}, upsert=True)
    await log_activity(user_id, "security", "Clave de IA guardada", body.provider)
    return {"ok": True}


@router.delete("/engines/keys/{provider}")
async def del_key(provider: str, user_id: str = Depends(uid)):
    if provider not in CATALOG:
        raise HTTPException(404, "Proveedor desconocido")
    s = await get_settings(user_id)
    if (s.get("active") or {}).get("provider") == provider and (s.get("active") or {}).get("key_source") == "own":
        raise HTTPException(409, "Ese motor está en uso con tu clave: cambia de motor primero")
    await db.ai_settings.update_one({"user_id": user_id}, {"$unset": {f"own_keys.{provider}": ""}})
    return {"ok": True}


@router.post("/engines/test")
async def test_engine(body: ActiveIn, user_id: str = Depends(uid)):
    from ai import complete
    s = await get_settings(user_id)
    _validate(body, s)
    eng = body.model_dump()
    if body.provider != "local":
        eng["api_key"] = EMERGENT_KEY if body.key_source != "own" else _fernet.decrypt(s["own_keys"][body.provider].encode()).decode()
    t0 = time.time()
    try:
        reply = await complete(user_id, eng, "Eres un test de conexión.", "Responde solo con la palabra: OK")
    except Exception as e:
        raise HTTPException(502, f"El motor no respondió: {str(e)[:200]}")
    return {"reply": reply[:200], "ms": int((time.time() - t0) * 1000)}


class DetectIn(BaseModel):
    device_id: str


@router.post("/engines/detect")
async def detect(body: DetectIn, user_id: str = Depends(uid)):
    from routes_control import run_cmd
    dev = await own_device(user_id, body.device_id)
    data = await run_cmd(user_id, body.device_id, "detect_models", {}, timeout=30)
    found = [{"device_id": dev["id"], "device_name": dev["name"], **m} for m in data.get("models", [])]
    s = await get_settings(user_id)
    keep = [m for m in s.get("local_models", []) if m["device_id"] != dev["id"]]
    await db.ai_settings.update_one({"user_id": user_id}, {"$set": {"local_models": keep + found}}, upsert=True)
    return {"models": found}
