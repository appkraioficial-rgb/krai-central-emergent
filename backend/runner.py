import asyncio
import re
import time

from ai import guarded_command, screen_goal
from core import clean, db, iso, is_stopped, log_activity, new_id, notify, save_screenshot, users
from hub import AgentOffline, CommandError, hub

RUNS: dict[str, dict] = {}


class LimitError(Exception):
    pass


class PermissionDenied(Exception):
    pass


class NeedsHelp(Exception):
    pass


class Budget:
    def __init__(self, max_steps, max_minutes):
        self.left, self.deadline = max_steps, time.time() + max_minutes * 60

    def tick(self):
        self.left -= 1
        if self.left < 0:
            raise LimitError("Límite de pasos alcanzado")
        if time.time() > self.deadline:
            raise LimitError("Límite de tiempo alcanzado")


def render(obj, vars_: dict):
    if isinstance(obj, str):
        return re.sub(r"\{\{\s*(\w+)\s*\}\}", lambda m: str(vars_.get(m.group(1), m.group(0))), obj)
    if isinstance(obj, list):
        return [render(x, vars_) for x in obj]
    if isinstance(obj, dict):
        return {k: render(v, vars_) for k, v in obj.items()}
    return obj


def _norm(p: str) -> str:
    return str(p).replace("/", "\\").rstrip("\\").lower()


FILE_ACTIONS = {"list_dir", "copy", "move", "delete", "mkdir", "read_chunk", "write_chunk", "file_hash", "finalize_file", "plugin"}


def _looks_like_path(v: str) -> bool:
    return bool(re.match(r"^([a-zA-Z]:[\\/]|[\\/]|~|\.\.?[\\/])", v))


def _strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _strings(v)


def check_permissions(skill: dict, action: str, params: dict, vars_: dict | None = None):
    perms = render(skill.get("permissions") or {}, vars_ or {})
    folders = [_norm(f) for f in perms.get("folders", []) if f]
    programs = [p.lower() for p in perms.get("programs", []) if p]
    if action in FILE_ACTIONS:
        for v in _strings(params):
            if not _looks_like_path(v):
                continue
            p = _norm(v)
            if ".." in p.split("\\") or not any(p == f or p.startswith(f + "\\") for f in folders):
                raise PermissionDenied(f"Carpeta no aprobada para esta habilidad: {v}")
    if action in ("open_app", "close_app", "check_program", "plugin"):
        target = str(params.get("target") or params.get("name") or params.get("pid") or "").lower()
        if not any(p in target for p in programs):
            raise PermissionDenied(f"Programa no aprobado para esta habilidad: {target}")


async def _save(run_id, **kw):
    await db.runs.update_one({"id": run_id}, {"$set": kw})
    run = clean(await db.runs.find_one({"id": run_id}))
    await users.send(run["user_id"], {"type": "run", "item": run})
    return run


async def _log(run_id, msg, status="info", shot_id=None, step=None):
    entry = {"at": iso(), "msg": msg, "status": status, "shot_id": shot_id, "step": step}
    await db.runs.update_one({"id": run_id}, {"$push": {"log": entry}})
    run = clean(await db.runs.find_one({"id": run_id}, {"log": {"$slice": -1}}))
    await users.send(run["user_id"], {"type": "run_log", "run_id": run_id, "entry": entry})


async def start_run(user_id, skill_id, device_id, variables, trigger="manual", schedule_id=None):
    skill = await db.skills.find_one({"id": skill_id, "user_id": user_id})
    if not skill:
        raise CommandError("Habilidad no encontrada")
    dev = await db.devices.find_one({"id": device_id, "user_id": user_id, "revoked": False})
    if not dev:
        raise CommandError("PC no encontrado")
    if not hub.online(device_id):
        raise AgentOffline("El PC no está conectado")
    defaults = {v["key"]: v.get("default", "") for v in skill.get("variables", [])}
    per_pc = (skill.get("device_overrides") or {}).get(device_id, {})
    run = {"id": new_id(), "user_id": user_id, "skill_id": skill_id, "skill_name": skill["name"],
           "skill_version": skill.get("version", 1), "device_id": device_id, "device_name": dev["name"],
           "trigger": trigger, "schedule_id": schedule_id, "status": "running", "variables": {**defaults, **per_pc, **variables},
           "current_step": 0, "total_steps": len(skill.get("steps", [])), "log": [], "shots": [],
           "started_at": iso(), "finished_at": None, "error": None}
    await db.runs.insert_one(dict(run))
    ev = asyncio.Event()
    ev.set()
    RUNS[run["id"]] = {"user_id": user_id, "device_id": device_id, "resume": ev, "correction": None}
    RUNS[run["id"]]["task"] = asyncio.create_task(_execute(run["id"]))
    await log_activity(user_id, "skill", f"Ejecutando: {skill['name']}", trigger, device_id)
    return clean(run)


async def wait_run(run_id, timeout):
    ctl = RUNS.get(run_id)
    if ctl:
        try:
            await asyncio.wait_for(asyncio.shield(ctl["task"]), timeout)
        except asyncio.TimeoutError:
            pass
    return clean(await db.runs.find_one({"id": run_id}))


async def _wait_resume(run_id, status, reason):
    ctl = RUNS[run_id]
    ctl["resume"].clear()
    run = await _save(run_id, status=status, pause_reason=reason)
    await notify(run["user_id"], "warning", "Habilidad en pausa" if status == "paused" else "El agente necesita ayuda",
                 f"{run['skill_name']}: {reason}", f"/ejecuciones/{run_id}")
    await ctl["resume"].wait()
    await _save(run_id, status="running", pause_reason=None)


async def _exec_step(run_id, skill, step, idx, user_id, device_id, budget, vars_):
    t = step.get("type", "action")
    if t == "wait":
        await asyncio.sleep(min(float(step.get("seconds", 1)), 120))
    elif t == "check":
        prog = step.get("program", "")
        res = await hub.send_command(user_id, device_id, "check_program", {"name": prog}, 30, source="skill")
        if not res.get("found"):
            raise CommandError(f"Programa necesario no instalado: {prog}")
    elif t == "screen":
        hints = "; ".join([*step.get("notes", []), *[c["text"] for c in skill.get("corrections", [])[-5:]]])
        async def on_log(m, sid):
            await _log(run_id, m, "info", sid, idx)
        for attempt in range(2):
            res = await screen_goal(user_id, device_id, step.get("goal", ""), hints, on_log=on_log, source="skill",
                                    budget=budget, ref=run_id)
            if res["status"] == "done":
                return
            await _log(run_id, f"Pantalla no esperada ({res['reason']}). " + ("Reintentando…" if attempt == 0 else ""), "warning", res.get("shot_id"), idx)
            await asyncio.sleep(2)
        raise NeedsHelp(res["reason"])
    else:
        action, params = step.get("action"), step.get("params") or {}
        check_permissions(skill, action, params, vars_)
        await guarded_command(user_id, device_id, action, params, "skill", f"Habilidad {skill['name']}")


async def _execute(run_id):
    run = await db.runs.find_one({"id": run_id})
    user_id, device_id = run["user_id"], run["device_id"]
    skill = await db.skills.find_one({"id": run["skill_id"]})
    limits = skill.get("limits") or {}
    budget = Budget(int(limits.get("max_steps", 60)), float(limits.get("max_minutes", 20)))
    steps = skill.get("steps", [])
    try:
        for prog in skill.get("requires", []):
            res = await hub.send_command(user_id, device_id, "check_program", {"name": prog}, 30, source="skill")
            if not res.get("found"):
                raise CommandError(f"Falta el programa necesario en este PC: {prog}")
            await _log(run_id, f"Programa encontrado: {prog}", "ok")
        i = 0
        while i < len(steps):
            if await is_stopped(user_id):
                raise asyncio.CancelledError()
            await RUNS[run_id]["resume"].wait()
            budget.tick()
            step = render(steps[i], run["variables"])
            await _save(run_id, current_step=i + 1)
            await _log(run_id, f"Paso {i + 1}: {step.get('description') or step.get('action') or step.get('goal')}", "running", step=i)
            try:
                await _exec_step(run_id, skill, step, i, user_id, device_id, budget, run["variables"])
            except CommandError as e:
                if e.code == "paused_user":
                    await _wait_resume(run_id, "paused", "Has usado el ratón o el teclado")
                    continue
                raise
            except NeedsHelp as e:
                await _wait_resume(run_id, "needs_help", str(e))
                corr = RUNS[run_id].pop("correction", None)
                if corr:
                    await save_correction(user_id, skill["id"], corr, steps[i].get("id"))
                    skill = await db.skills.find_one({"id": skill["id"]})
                continue
            await _log(run_id, f"Paso {i + 1} completado", "ok", step=i)
            i += 1
        await _finish(run_id, "done")
    except asyncio.CancelledError:
        await _finish(run_id, "cancelled", "Detenido")
    except (CommandError, AgentOffline, PermissionDenied, LimitError, KeyError) as e:
        await _finish(run_id, "failed", str(e))
    except Exception as e:
        await _finish(run_id, "failed", f"Error inesperado: {e}")
    finally:
        RUNS.pop(run_id, None)


async def _finish(run_id, status, error=None):
    run = await db.runs.find_one({"id": run_id})
    user_id = run["user_id"]
    shots = run.get("shots", [])
    if hub.online(run["device_id"]) and not await is_stopped(user_id):
        try:
            shot = await hub.send_command(user_id, run["device_id"], "screenshot", {"max_width": 1280, "quality": 60}, 30, source="final")
            shots.append(await save_screenshot(user_id, shot["image"], run["device_id"], "run", run_id))
        except Exception:
            pass
    await _save(run_id, status=status, error=error, finished_at=iso(), shots=shots)
    await log_activity(user_id, "skill", f"{run['skill_name']}: {status}", error or "", run["device_id"], "ok" if status == "done" else "failed")
    await notify(user_id, "success" if status == "done" else "error",
                 f"{run['skill_name']} {'completada' if status == 'done' else 'no terminó'}", error or "", f"/ejecuciones/{run_id}")


async def save_correction(user_id, skill_id, text, step_id=None):
    corr = {"id": new_id(), "text": text, "step_id": step_id, "at": iso()}
    await db.skills.update_one({"id": skill_id, "user_id": user_id}, {"$push": {"corrections": corr}})
    if step_id:
        await db.skills.update_one({"id": skill_id, "steps.id": step_id}, {"$push": {"steps.$.notes": text}})
    await log_activity(user_id, "skill", "Corrección guardada", text[:200])
    return corr


def resume_run(run_id, correction=None):
    ctl = RUNS.get(run_id)
    if not ctl:
        return False
    ctl["correction"] = correction
    ctl["resume"].set()
    return True


async def cleanup_after_restart():
    """In-memory run state is lost on restart: close what was left open."""
    await db.runs.update_many({"status": {"$in": ["running", "paused", "needs_help"]}},
                              {"$set": {"status": "failed", "error": "El servidor se reinició durante la ejecución", "finished_at": iso()}})
    await db.confirmations.update_many({"status": "pending"}, {"$set": {"status": "expired"}})


async def cancel_user_runs(user_id):
    for rid, ctl in list(RUNS.items()):
        if ctl["user_id"] == user_id:
            ctl["task"].cancel()


async def on_agent_event(user_id, device_id, msg):
    if msg.get("event") == "user_activity":
        for rid, ctl in list(RUNS.items()):
            if ctl["device_id"] == device_id and ctl["resume"].is_set():
                ctl["resume"].clear()
                run = await _save(rid, status="paused", pause_reason="Has usado el ratón o el teclado")
                await notify(user_id, "warning", "Agente en pausa", f"{run['skill_name']}: detecté que usas el PC", f"/ejecuciones/{rid}")
        await users.send(user_id, {"type": "agent_event", "device_id": device_id, "event": msg})
