import base64
import ctypes
import glob
import hashlib
import io
import os
import platform
import shutil
import socket
import string
import subprocess
from datetime import datetime

import psutil

import plugins
from discovery import invite_pairing, scan_network
from recorder import recorder

KNOWN_PROGRAMS = {
    "lightroom": [r"C:\Program Files\Adobe\Adobe Lightroom Classic\Lightroom.exe"],
    "photoshop": [r"C:\Program Files\Adobe\Adobe Photoshop *\Photoshop.exe"],
    "excel": [r"C:\Program Files\Microsoft Office\root\Office16\EXCEL.EXE"],
    "chrome": [r"C:\Program Files\Google\Chrome\Application\chrome.exe"],
    "notepad": [r"C:\Windows\System32\notepad.exe"],
}
_last_scale = 1.0


class ActionError(Exception):
    def __init__(self, msg, code=None):
        super().__init__(msg)
        self.code = code


def _need(params, *keys):
    for k in keys:
        if not params.get(k):
            raise ActionError(f"Falta el dato '{k}'")


def sys_info(_):
    info = {"hostname": socket.gethostname(), "os": f"{platform.system()} {platform.release()}", "user": os.environ.get("USERNAME") or os.environ.get("USER"),
            "cpu_count": psutil.cpu_count(), "ram_gb": round(psutil.virtual_memory().total / 1e9, 1)}
    try:
        info["screen"] = list(_gui().size())
    except Exception:
        info["screen"] = None
    return info


def quick_stats():
    return {"cpu": psutil.cpu_percent(), "ram": psutil.virtual_memory().percent}


def plugin_names():
    return list(plugins.REGISTRY)


def list_dir(p):
    path = p.get("path") or ""
    if not path:
        if os.name == "nt":
            return {"path": "", "entries": [{"name": f"{d}:\\", "path": f"{d}:\\", "is_dir": True} for d in string.ascii_uppercase if os.path.exists(f"{d}:\\")]}
        path = os.path.expanduser("~")
    if not os.path.isdir(path):
        raise ActionError(f"No existe la carpeta: {path}")
    out = []
    with os.scandir(path) as it:
        for e in it:
            try:
                st = e.stat()
                out.append({"name": e.name, "path": e.path, "is_dir": e.is_dir(), "size": st.st_size if e.is_file() else None,
                            "modified": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="minutes")})
            except OSError:
                continue
    out.sort(key=lambda x: (not x["is_dir"], x["name"].lower()))
    return {"path": os.path.abspath(path), "parent": os.path.dirname(os.path.abspath(path)), "entries": out[:1000]}


def copy(p):
    _need(p, "src", "dst")
    if os.path.isdir(p["src"]):
        shutil.copytree(p["src"], p["dst"], dirs_exist_ok=True)
    else:
        dst = os.path.join(p["dst"], os.path.basename(p["src"])) if os.path.isdir(p["dst"]) else p["dst"]
        shutil.copy2(p["src"], dst)
    return {"ok": True}


def move(p):
    _need(p, "src", "dst")
    return {"path": shutil.move(p["src"], p["dst"])}


def delete(p):
    _need(p, "path")
    if os.path.isdir(p["path"]):
        shutil.rmtree(p["path"])
    else:
        os.remove(p["path"])
    return {"ok": True}


def mkdir(p):
    _need(p, "path")
    os.makedirs(p["path"], exist_ok=True)
    return {"ok": True}


def list_processes(_):
    procs = []
    for pr in psutil.process_iter(["pid", "name", "memory_info", "cpu_percent", "exe"]):
        try:
            procs.append({"pid": pr.info["pid"], "name": pr.info["name"], "cpu": pr.info["cpu_percent"],
                          "mem_mb": round(pr.info["memory_info"].rss / 1e6, 1) if pr.info["memory_info"] else 0})
        except (psutil.Error, AttributeError):
            continue
    procs.sort(key=lambda x: -x["mem_mb"])
    return {"processes": procs[:200]}


def check_program(p):
    _need(p, "name")
    name = p["name"].lower()
    for pattern in KNOWN_PROGRAMS.get(name, []):
        hits = glob.glob(pattern)
        if hits:
            return {"found": True, "path": hits[0]}
    which = shutil.which(name)
    if which:
        return {"found": True, "path": which}
    for root in filter(None, [os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), os.environ.get("LOCALAPPDATA")]):
        for hit in glob.glob(os.path.join(root, "*", "*.exe")) + glob.glob(os.path.join(root, "*", "*", "*.exe")):
            if name in os.path.basename(hit).lower():
                return {"found": True, "path": hit}
    return {"found": False}


def open_app(p):
    _need(p, "target")
    target, args = p["target"], p.get("args") or []
    if not os.path.exists(target):
        found = check_program({"name": target})
        if found["found"]:
            target = found["path"]
    if os.name == "nt" and not args:
        os.startfile(target)  # noqa
    else:
        subprocess.Popen([target, *args])
    return {"started": target}


def close_app(p):
    pid, name, n = p.get("pid"), str(p.get("name") or "").lower(), 0
    for pr in psutil.process_iter(["pid", "name"]):
        if (pid and pr.info["pid"] == int(pid)) or (name and name in (pr.info["name"] or "").lower()):
            try:
                pr.terminate()
                n += 1
            except psutil.Error:
                pass
    if not n:
        raise ActionError("No se encontró ese programa en marcha")
    return {"closed": n}


def screenshot(p):
    global _last_scale
    try:
        import mss
        from PIL import Image
    except ImportError:
        raise ActionError("Faltan componentes de captura (mss/Pillow)")
    try:
        sct = mss.mss()
    except Exception:
        raise ActionError("No hay pantalla disponible para capturar")
    with sct as s:
        raw = s.grab(s.monitors[1])
        img = Image.frombytes("RGB", raw.size, raw.rgb)
    max_w = int(p.get("max_width") or 1600)
    scale = min(1.0, max_w / img.width)
    if scale < 1:
        img = img.resize((int(img.width * scale), int(img.height * scale)))
    _last_scale = scale
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=int(p.get("quality") or 70))
    return {"image": base64.b64encode(buf.getvalue()).decode(), "width": img.width, "height": img.height, "scale": scale}


def _gui():
    try:
        import mouseinfo  # noqa: F401
    except BaseException:  # sin tkinter, mouseinfo cierra el proceso: lo sustituimos
        import sys
        import types
        sys.modules["mouseinfo"] = types.ModuleType("mouseinfo")
    import pyautogui
    pyautogui.FAILSAFE = True
    return pyautogui


def mouse_click(p):
    g = _gui()
    g.click(int(p["x"]), int(p["y"]), clicks=2 if p.get("double") else 1, button=p.get("button", "left"))
    return {"ok": True}


def type_text(p):
    g, text = _gui(), p.get("text", "")
    if text.isascii():
        g.write(text, interval=0.02)
    else:
        import pyperclip
        pyperclip.copy(text)
        g.hotkey("ctrl", "v")
    return {"ok": True}


def hotkey(p):
    _gui().hotkey(*p.get("keys", []))
    return {"ok": True}


def scroll(p):
    _gui().scroll(int(p.get("dy", -3)) * 100)
    return {"ok": True}


def run_command(p):
    _need(p, "command")
    r = subprocess.run(p["command"], shell=True, capture_output=True, text=True, timeout=int(p.get("timeout", 120)))
    return {"code": r.returncode, "stdout": r.stdout[-4000:], "stderr": r.stderr[-2000:]}


def file_hash(p):
    _need(p, "path")
    h = hashlib.sha256()
    with open(p["path"], "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return {"size": os.path.getsize(p["path"]), "sha256": h.hexdigest()}


def read_chunk(p):
    with open(p["path"], "rb") as f:
        f.seek(int(p.get("offset", 0)))
        data = f.read(int(p.get("size", 262144)))
        eof = f.tell() >= os.path.getsize(p["path"])
    return {"data": base64.b64encode(data).decode(), "eof": eof}


def write_chunk(p):
    path = p["path"] + ".kraipart" if p.get("temp") else p["path"]
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    mode = "wb" if p.get("truncate") else "r+b"
    with open(path, mode) as f:
        f.seek(int(p.get("offset", 0)))
        f.write(base64.b64decode(p.get("data", "")))
    return {"ok": True}


def finalize_file(p):
    part = p["path"] + ".kraipart"
    digest = file_hash({"path": part})["sha256"]
    if digest != p.get("sha256"):
        os.remove(part)
        raise ActionError("El archivo recibido está incompleto o dañado")
    os.replace(part, p["path"])
    return {"sha256": digest}


def record_start(_):
    recorder.start()
    return {"recording": True}


def record_stop(_):
    return {"events": recorder.stop()}


def plugin(p):
    _need(p, "name", "action")
    mod = plugins.REGISTRY.get(p["name"].lower())
    if not mod:
        raise ActionError(f"Plugin no instalado: {p['name']}")
    fn = mod.ACTIONS.get(p["action"])
    if not fn:
        raise ActionError(f"El plugin {p['name']} no tiene la acción {p['action']}")
    return fn(p.get("params") or {})


def _clip():
    try:
        import pyperclip
        return pyperclip
    except ImportError:
        raise ActionError("Este PC no tiene acceso al portapapeles")


def set_clipboard(p):
    try:
        _clip().copy(p.get("text", ""))
    except ActionError:
        raise
    except Exception:
        raise ActionError("No se pudo escribir en el portapapeles del PC")
    return {"ok": True}


def get_clipboard(_):
    try:
        return {"text": _clip().paste() or ""}
    except ActionError:
        raise
    except Exception:
        raise ActionError("No se pudo leer el portapapeles del PC")


LOCAL_SERVERS = {"ollama": "http://127.0.0.1:11434", "lmstudio": "http://127.0.0.1:1234"}


def _http_json(url, body=None, timeout=5):
    import json
    import urllib.request
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"}, method="POST" if body is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def detect_models(_):
    models = []
    try:
        for m in _http_json(LOCAL_SERVERS["ollama"] + "/api/tags").get("models", []):
            models.append({"server": "ollama", "name": m["name"], "size": m.get("size")})
    except Exception:
        pass
    try:
        for m in _http_json(LOCAL_SERVERS["lmstudio"] + "/v1/models").get("data", []):
            models.append({"server": "lmstudio", "name": m["id"]})
    except Exception:
        pass
    return {"models": models}


def local_chat(p):
    msgs = [{"role": "system", "content": p.get("system", "")}, {"role": "user", "content": p.get("prompt", "")}]
    try:
        if p.get("server") == "lmstudio":
            r = _http_json(LOCAL_SERVERS["lmstudio"] + "/v1/chat/completions", {"model": p["model"], "messages": msgs}, 280)
            return {"text": r["choices"][0]["message"]["content"]}
        r = _http_json(LOCAL_SERVERS["ollama"] + "/api/chat", {"model": p["model"], "messages": msgs, "stream": False}, 280)
        return {"text": r["message"]["content"]}
    except Exception as e:
        raise ActionError(f"El modelo local no respondió: {str(e)[:120]}")


def list_plugins(_):
    return {"plugins": [{"name": n, "actions": list(m.ACTIONS)} for n, m in plugins.REGISTRY.items()]}


HANDLERS = {f.__name__: f for f in [sys_info, list_dir, copy, move, delete, mkdir, list_processes, check_program, open_app,
                                    close_app, screenshot, mouse_click, type_text, hotkey, scroll, run_command, file_hash,
                                    read_chunk, write_chunk, finalize_file, record_start, record_stop, plugin, list_plugins,
                                    set_clipboard, get_clipboard, detect_models, local_chat,
                                    scan_network, invite_pairing]}


def run(action, params):
    fn = HANDLERS.get(action)
    if not fn:
        raise ActionError(f"Acción desconocida: {action}")
    try:
        return fn(params)
    except (FileNotFoundError, PermissionError, OSError) as e:
        raise ActionError(f"{type(e).__name__}: {e}")


def foreground_title():
    if os.name != "nt":
        return ""
    try:
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        buf = ctypes.create_unicode_buffer(512)
        ctypes.windll.user32.GetWindowTextW(hwnd, buf, 512)
        return buf.value
    except Exception:
        return ""
