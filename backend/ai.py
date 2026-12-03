import asyncio
import json
import time

from emergentintegrations.llm.chat import ImageContent, LlmChat, StreamDone, TextDelta, ToolCallReady, UserMessage

from core import AI_MODEL, DANGEROUS, EMERGENT_KEY, db, iso, is_stopped, new_id, request_confirmation, save_screenshot, users
from hub import AgentOffline, CommandError, hub

AGENT_ACTIONS = ["list_dir", "copy", "move", "delete", "mkdir", "list_processes", "open_app", "close_app",
                 "screenshot", "sys_info", "check_program", "run_command", "mouse_click", "type_text",
                 "hotkey", "scroll", "plugin", "list_plugins"]


PARAMS_DOC = ("list_dir{path}, copy{src,dst}, move{src,dst}, delete{path}, mkdir{path}, open_app{target,args}, "
              "close_app{name|pid}, check_program{name}, run_command{command}, mouse_click{x,y,button,double}, "
              "type_text{text}, hotkey{keys:[...]}, scroll{dy}, screenshot{}, plugin{name,action,params}")


def llm(session: str, system: str, eng: dict | None = None) -> LlmChat:
    if not eng:
        return LlmChat(api_key=EMERGENT_KEY, session_id=session, system_message=system).with_model(*AI_MODEL)
    return LlmChat(api_key=eng["api_key"], session_id=session, system_message=system).with_model(eng["provider"], eng["model"])


async def engine(user_id, allow_local=True):
    from routes_engines import resolve_engine
    return await resolve_engine(user_id, allow_local)


async def complete(user_id, eng, system, text) -> str:
    if eng["provider"] == "local":
        res = await hub.send_command(user_id, eng["device_id"], "local_chat", {"server": eng.get("server"), "model": eng["model"],
                                     "system": system, "prompt": text}, 300, source="ai")
        return res.get("text", "")
    return await llm(new_id(), system, eng).send_message(UserMessage(text=text))


def parse_json(text: str):
    s, e = text.find("{"), text.rfind("}")
    if s < 0 or e < 0:
        raise ValueError("La IA no devolvió JSON")
    return json.loads(text[s:e + 1])


def danger_of(action: str, params: dict) -> str | None:
    if action in DANGEROUS:
        return action
    target = str(params.get("target", "")).lower()
    if action == "open_app" and (target.endswith(".msi") or "setup" in target or "install" in target):
        return "install"
    if action == "plugin" and params.get("external"):
        return "send_external"
    return None


async def guarded_command(user_id, device_id, action, params, source, context=""):
    """Runs an agent-decided command, asking the user first for risky ones."""
    danger = danger_of(action, params)
    if danger:
        ok = await request_confirmation(user_id, action, params, device_id, f"El agente quiere: {danger}", context)
        if not ok:
            raise CommandError("El usuario rechazó la acción", "rejected")
    return await hub.send_command(user_id, device_id, action, params, 120, source=source)


# ---------- Screen control (vision) ----------
SCREEN_SYS = """Eres el módulo de visión del agente KRAI que maneja un PC Windows mirando la pantalla.
Recibes un objetivo y una captura. Responde SOLO con JSON:
{"status": "act" | "done" | "unexpected", "reason": "frase corta en español",
 "actions": [{"type":"click","x":0,"y":0,"button":"left","double":false} | {"type":"type","text":"..."} |
             {"type":"hotkey","keys":["ctrl","s"]} | {"type":"scroll","dy":-3} | {"type":"wait","seconds":1}]}
- "done" si el objetivo ya está cumplido en la captura.
- "unexpected" si la pantalla no es la que corresponde (ventana equivocada, error, diálogo desconocido).
- Coordenadas en píxeles de la captura. Máximo 4 acciones por respuesta. Sé preciso."""


async def do_input(user_id, device_id, a: dict, scale: float, source):
    t = a.get("type")
    if t == "click":
        await hub.send_command(user_id, device_id, "mouse_click", {"x": int(a["x"] / scale), "y": int(a["y"] / scale),
                               "button": a.get("button", "left"), "double": bool(a.get("double"))}, 20, source=source)
    elif t == "type":
        await hub.send_command(user_id, device_id, "type_text", {"text": a.get("text", "")}, 60, source=source)
    elif t == "hotkey":
        await hub.send_command(user_id, device_id, "hotkey", {"keys": a.get("keys", [])}, 20, source=source)
    elif t == "scroll":
        await hub.send_command(user_id, device_id, "scroll", {"dy": int(a.get("dy", -3))}, 20, source=source)
    elif t == "wait":
        await asyncio.sleep(min(float(a.get("seconds", 1)), 10))


async def screen_goal(user_id, device_id, goal, hints="", max_iters=6, on_log=None, source="ai", budget=None, ref=None):
    shot_id, reason = None, ""
    for i in range(max_iters):
        if budget:
            budget.tick()
        shot = await hub.send_command(user_id, device_id, "screenshot", {"max_width": 1280, "quality": 60}, 30, source=source)
        img, scale = shot["image"], float(shot.get("scale") or 1)
        shot_id = await save_screenshot(user_id, img, device_id, source, ref)
        prompt = (f"Objetivo: {goal}\nCorrecciones y notas guardadas: {hints or 'ninguna'}\n"
                  f"Intento {i + 1}/{max_iters}. Captura de {shot.get('width')}x{shot.get('height')} px.")
        resp = await llm(new_id(), SCREEN_SYS, await engine(user_id, False)).send_message(UserMessage(text=prompt, file_contents=[ImageContent(image_base64=img)]))
        try:
            d = parse_json(resp)
        except (ValueError, json.JSONDecodeError):
            d = {"status": "unexpected", "reason": "Respuesta de visión no válida"}
        reason = d.get("reason", "")
        if on_log:
            await on_log(f"Pantalla ({d.get('status')}): {reason}", shot_id)
        if d.get("status") in ("done", "unexpected"):
            return {"status": d["status"], "reason": reason, "shot_id": shot_id}
        for a in (d.get("actions") or [])[:4]:
            await do_input(user_id, device_id, a, scale, source)
        await asyncio.sleep(1.2)
    return {"status": "gave_up", "reason": reason or "No se alcanzó el objetivo", "shot_id": shot_id}


# ---------- Chat agent ----------
CHAT_SYS = """Eres KRAI, el agente de IA personal del usuario. Controlas sus PCs Windows vinculados.
Responde siempre en español, breve y claro, en texto plano (sin tablas, sin emojis, sin encabezados markdown).
Para cualquier petición que implique hacer algo en un PC:
1. Llama SIEMPRE primero a make_plan con los pasos (máx. 8), aunque sea un solo paso.
2. Ejecuta cada paso, marcándolo con set_step (running → done/failed).
3. Prefiere habilidades guardadas (run_skill) y acciones directas (device_action) antes que manejar la pantalla (screen_task).
Las acciones peligrosas (borrar, instalar, ejecutar comandos, enviar fuera) piden confirmación automáticamente.
Usa remember para guardar datos útiles que el usuario te enseñe (preferencias, rutas)."""

TOOLS = [
    {"type": "function", "function": {"name": "make_plan", "description": "Define el plan por pasos visible para el usuario",
     "parameters": {"type": "object", "properties": {"steps": {"type": "array", "items": {"type": "string"}}}, "required": ["steps"]}}},
    {"type": "function", "function": {"name": "set_step", "description": "Actualiza el estado de un paso del plan (índice desde 0)",
     "parameters": {"type": "object", "properties": {"index": {"type": "integer"}, "status": {"type": "string", "enum": ["running", "done", "failed"]},
                    "note": {"type": "string"}}, "required": ["index", "status"]}}},
    {"type": "function", "function": {"name": "list_devices", "description": "Lista los PCs vinculados y si están en línea",
     "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "device_action", "description": "Ejecuta una acción en un PC. Parámetros exactos: " + PARAMS_DOC,
     "parameters": {"type": "object", "properties": {"device_id": {"type": "string"}, "action": {"type": "string", "enum": AGENT_ACTIONS},
                    "params": {"type": "object"}}, "required": ["device_id", "action"]}}},
    {"type": "function", "function": {"name": "screen_task", "description": "Maneja la pantalla del PC mirando capturas hasta cumplir un objetivo visual concreto",
     "parameters": {"type": "object", "properties": {"device_id": {"type": "string"}, "goal": {"type": "string"}}, "required": ["device_id", "goal"]}}},
    {"type": "function", "function": {"name": "list_skills", "description": "Lista las habilidades guardadas con sus variables",
     "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "run_skill", "description": "Ejecuta una habilidad guardada en un PC y espera el resultado",
     "parameters": {"type": "object", "properties": {"skill_id": {"type": "string"}, "device_id": {"type": "string"},
                    "variables": {"type": "object"}}, "required": ["skill_id", "device_id"]}}},
    {"type": "function", "function": {"name": "list_credentials", "description": "Lista las credenciales guardadas (sin contraseñas)",
     "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "type_credential", "description": "Escribe en el PC el usuario o la contraseña de una credencial guardada (en el campo que tenga el foco). Pide confirmación al usuario.",
     "parameters": {"type": "object", "properties": {"credential_id": {"type": "string"}, "device_id": {"type": "string"},
                    "field": {"type": "string", "enum": ["username", "password"]}}, "required": ["credential_id", "device_id", "field"]}}},
    {"type": "function", "function": {"name": "remember", "description": "Guarda un dato en la memoria permanente del agente",
     "parameters": {"type": "object", "properties": {"fact": {"type": "string"}}, "required": ["fact"]}}},
]
CHAT_TASKS: dict[str, asyncio.Task] = {}


async def _context(user_id) -> str:
    mem = await db.memory.find({"user_id": user_id}, {"_id": 0}).sort("at", -1).to_list(40)
    devs = await db.devices.find({"user_id": user_id, "revoked": False}, {"_id": 0, "id": 1, "name": 1}).to_list(50)
    dev_txt = "\n".join(f"- {d['name']} (id {d['id']}, {'en línea' if hub.online(d['id']) else 'apagado'})" for d in devs) or "ninguno"
    mem_txt = "\n".join(f"- {m['fact']}" for m in mem) or "vacía"
    return f"\n\nPCs:\n{dev_txt}\n\nMemoria:\n{mem_txt}"


async def _dispatch(user_id, task_id, name, args, plan):
    async def emit(kind, **kw):
        await users.send(user_id, {"type": "chat", "task_id": task_id, "kind": kind, **kw})
    if name == "make_plan":
        plan[:] = [{"title": s, "status": "pending", "note": ""} for s in args.get("steps", [])[:8]]
        await emit("plan", plan=plan)
        return {"ok": True}
    if name == "set_step":
        i = int(args.get("index", 0))
        if 0 <= i < len(plan):
            plan[i]["status"], plan[i]["note"] = args.get("status", "done"), args.get("note", "")
            await emit("plan", plan=plan)
        return {"ok": True}
    if name == "list_devices":
        devs = await db.devices.find({"user_id": user_id, "revoked": False}, {"_id": 0, "id": 1, "name": 1, "info": 1}).to_list(50)
        return [{**d, "online": hub.online(d["id"])} for d in devs]
    if name == "list_skills":
        return await db.skills.find({"user_id": user_id}, {"_id": 0, "id": 1, "name": 1, "description": 1, "variables": 1}).to_list(100)
    if name == "list_credentials":
        return await db.credentials.find({"user_id": user_id}, {"_id": 0, "id": 1, "name": 1, "site": 1, "username": 1}).to_list(100)
    if name == "type_credential":
        from routes_extra import reveal_secret
        c = await db.credentials.find_one({"id": args["credential_id"], "user_id": user_id})
        if not c:
            return {"error": "Credencial no encontrada"}
        ok = await request_confirmation(user_id, "use_credential", {"credencial": c["name"], "campo": args["field"]},
                                        args["device_id"], f"El agente quiere escribir {args['field']} de «{c['name']}»", "Chat")
        if not ok:
            return {"error": "El usuario rechazó usar la credencial"}
        value = c.get("username", "") if args["field"] == "username" else reveal_secret(c)
        await hub.send_command(user_id, args["device_id"], "type_text", {"text": value}, 60, source="chat", redact=True)
        await db.credentials.update_one({"id": c["id"]}, {"$set": {"last_used_at": iso()}})
        return {"ok": True, "note": "Escrito (el valor no se muestra)"}
    if name == "remember":
        await db.memory.insert_one({"id": new_id(), "user_id": user_id, "fact": args["fact"][:500], "at": iso()})
        return {"ok": True}
    await emit("tool", name=name, args=args)
    if name == "device_action":
        data = await guarded_command(user_id, args["device_id"], args["action"], args.get("params") or {}, "chat")
        if isinstance(data, dict) and data.get("image"):
            sid = await save_screenshot(user_id, data.pop("image"), args["device_id"], "chat", task_id)
            await emit("shot", shot_id=sid)
            data = {"shot_id": sid, "note": "Captura guardada"}
        return data
    if name == "screen_task":
        res = await screen_goal(user_id, args["device_id"], args["goal"], source="chat", ref=task_id)
        if res.get("shot_id"):
            await emit("shot", shot_id=res["shot_id"])
        return res
    if name == "run_skill":
        from runner import start_run, wait_run
        run = await start_run(user_id, args["skill_id"], args["device_id"], args.get("variables") or {}, "chat")
        final = await wait_run(run["id"], 900)
        return {"run_id": run["id"], "status": final.get("status"), "error": final.get("error")}
    return {"error": "herramienta desconocida"}


async def run_chat_task(user_id, task_id, text, thread_id=None, attachments=None):
    plan, full, started, used_tools, eng_kind = [], "", time.time(), False, "cloud"
    try:
        history = await db.chat_messages.find({"user_id": user_id, "thread_id": thread_id}, {"_id": 0}).sort("created_at", -1).to_list(10)
        transcript = "\n".join(f"{m['role']}: {m['content'][:600]}" for m in reversed(history[1:]) if m.get("engine") != "local")
        eng = await engine(user_id)
        prompt = (f"Conversación previa:\n{transcript}\n\n" if transcript else "") + f"Petición: {text}"
        if eng["provider"] == "local":
            eng_kind = "local"
            if not hub.online(eng["device_id"]):
                full = "El PC con el modelo local está apagado o desconectado. Enciéndelo o elige otro motor en Motores IA."
                return
            full = await complete(user_id, eng, "Eres KRAI, asistente personal. Responde en español. Con un modelo local no puedes controlar los PCs.", prompt)
            await users.send(user_id, {"type": "chat", "task_id": task_id, "kind": "delta", "text": full})
            return
        chat = llm(task_id, CHAT_SYS + await _context(user_id), eng).with_tools(TOOLS, tool_choice="auto")
        files_txt, images = await attachment_context(user_id, attachments or [])
        msg = UserMessage(text=prompt + files_txt, **({"file_contents": images} if images else {}))
        for _ in range(25):
            if await is_stopped(user_id):
                full += "\n\n[Detenido por la parada de emergencia]"
                break
            pending = []
            if full and not full.endswith("\n"):
                full += "\n\n"
                await users.send(user_id, {"type": "chat", "task_id": task_id, "kind": "delta", "text": "\n\n"})
            async for ev in chat.stream_message(msg):
                if isinstance(ev, TextDelta):
                    full += ev.content
                    await users.send(user_id, {"type": "chat", "task_id": task_id, "kind": "delta", "text": ev.content})
                elif isinstance(ev, ToolCallReady):
                    pending.append(ev.tool_call)
                elif isinstance(ev, StreamDone):
                    break
            used_tools = used_tools or bool(pending)
            if not pending:
                break
            for tc in pending:
                args = tc.arguments if isinstance(tc.arguments, dict) else json.loads(tc.arguments or "{}")
                try:
                    result = await _dispatch(user_id, task_id, tc.name, args, plan)
                except (AgentOffline, CommandError, KeyError, ValueError) as e:
                    result = {"error": str(e)}
                chat.add_tool_result(tc.id, json.dumps(result, ensure_ascii=False, default=str)[:6000])
            msg = None
            if time.time() - started > 600:
                full += "\n\n[Límite de tiempo alcanzado: tarea detenida]"
                break
        else:
            full += "\n\n[Límite de pasos alcanzado: tarea detenida]"
    except asyncio.CancelledError:
        full += "\n\n[Tarea cancelada]"
    except Exception as e:
        full += f"\n\n[Error: {e}]"
    finally:
        CHAT_TASKS.pop(task_id, None)
        if not plan and used_tools:
            plan = [{"title": text[:90], "status": "done", "note": ""}]
        await db.chat_messages.insert_one({"id": new_id(), "user_id": user_id, "role": "assistant", "content": full.strip(),
                                           "plan": plan, "engine": eng_kind, "task_id": task_id, "thread_id": thread_id, "created_at": iso()})
        await db.threads.update_one({"id": thread_id}, {"$set": {"updated_at": iso()}})
        await users.send(user_id, {"type": "chat", "task_id": task_id, "thread_id": thread_id, "kind": "done", "text": full.strip(), "plan": plan})


TEXT_EXT = (".txt", ".md", ".csv", ".json", ".xml", ".html", ".py", ".js", ".ts", ".log", ".ini", ".yaml", ".yml", ".sql", ".css")


async def attachment_context(user_id, ids):
    """Text files go inline, images go to vision; other files are referenced so the agent can send them to a PC."""
    from starlette.concurrency import run_in_threadpool
    from core import _get
    import base64
    txt, images = "", []
    for f in await db.cloud.find({"user_id": user_id, "id": {"$in": ids[:10]}, "is_deleted": False}).to_list(10):
        name, ctype = f["name"], f.get("content_type") or ""
        if ctype.startswith("image/") and f["size"] < 5 * 1024 * 1024:
            data, _ = await run_in_threadpool(_get, f["storage_path"])
            images.append(ImageContent(image_base64=base64.b64encode(data).decode()))
            txt += f"\n[Imagen adjunta: {name}]"
        elif name.lower().endswith(TEXT_EXT) and f["size"] < 2 * 1024 * 1024:
            data, _ = await run_in_threadpool(_get, f["storage_path"])
            txt += f"\n\n[Archivo adjunto {name}]\n{data.decode('utf-8', 'ignore')[:20000]}"
        else:
            txt += f"\n[Archivo adjunto {name} ({f['size']} bytes) guardado en Mi nube, id {f['id']}]"
    return txt, images


# ---------- Teach mode ----------
TEACH_SYS = f"""Conviertes una grabación de acciones en un PC Windows y la explicación del usuario en una HABILIDAD reutilizable.
Responde SOLO JSON con esta forma:
{{"name": "...", "description": "...", "requires": ["nombre de programa, ej. lightroom"],
 "permissions": {{"folders": ["C:\\\\ruta"], "programs": ["lightroom"]}},
 "variables": [{{"key": "carpeta", "label": "Carpeta de fotos", "default": "C:\\\\Fotos"}}],
 "steps": [
   {{"type": "action", "action": "<una de: {', '.join(AGENT_ACTIONS)}>", "params": {{}}, "description": "..."}},
   {{"type": "screen", "goal": "objetivo visual concreto", "description": "..."}},
   {{"type": "wait", "seconds": 2, "description": "..."}},
   {{"type": "check", "program": "lightroom", "description": "..."}}
 ]}}
Parámetros EXACTOS de cada acción (usa estos nombres): {PARAMS_DOC}
Plugins: lightroom{{find, open_catalog{{catalog}}, queue_export{{preset,output,collection}}}}.
En permissions.folders pon rutas reales o {{{{clave}}}} de una variable de carpeta. Conserva las rutas exactamente como las escribe el usuario.
Reglas: usa {{{{clave}}}} en params/goal para lo que cambia cada vez (carpetas, presets, nombres).
Prefiere acciones directas y plugins (action "plugin" con params {{"name","action","params"}}) y usa "screen" solo cuando no haya otra forma.
Todo en español."""


async def teach_convert(user_id, events: list, explanation: str, name: str, plugins: list) -> dict:
    ev_txt = json.dumps(events[:300], ensure_ascii=False)[:20000]
    prompt = (f"Nombre sugerido: {name or '(elige uno)'}\nPlugins disponibles en el PC: {plugins or 'ninguno'}\n"
              f"Explicación del usuario:\n{explanation or '(sin explicación)'}\n\nEventos grabados:\n{ev_txt}")
    return parse_json(await llm(new_id(), TEACH_SYS, await engine(user_id, False)).send_message(UserMessage(text=prompt)))
