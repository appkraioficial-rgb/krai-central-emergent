"""Plugin de Lightroom Classic.
- find / open_catalog: fiables (línea de comandos de Lightroom).
- queue_export: EXPERIMENTAL. Deja un trabajo en la cola que lee el plugin Lua KRAIBridge.lrplugin
  (carpeta lightroom-bridge). Se valida en el paso 4 antes de darlo por bueno.
Crear el catálogo e importar se hace con pasos de pantalla en la habilidad."""
import glob
import json
import os
import subprocess
import time
import uuid

NAME = "lightroom"
PATTERNS = [r"C:\Program Files\Adobe\Adobe Lightroom Classic\Lightroom.exe",
            r"C:\Program Files\Adobe\Adobe Lightroom Classic*\Lightroom.exe"]
QUEUE = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "KRAIAgentNext", "lightroom", "queue")


def find(_):
    for p in PATTERNS:
        hits = glob.glob(p)
        if hits:
            return {"found": True, "path": hits[0]}
    return {"found": False}


def open_catalog(params):
    exe = find({})
    if not exe["found"]:
        raise RuntimeError("Lightroom Classic no está instalado")
    cat = params.get("catalog")
    subprocess.Popen([exe["path"], cat] if cat else [exe["path"]])
    return {"started": True, "catalog": cat}


def queue_export(params):
    os.makedirs(QUEUE, exist_ok=True)
    job = {"id": uuid.uuid4().hex, "preset": params.get("preset"), "output": params.get("output"),
           "collection": params.get("collection"), "created": time.time()}
    with open(os.path.join(QUEUE, job["id"] + ".json"), "w", encoding="utf-8") as f:
        json.dump(job, f)
    return {"queued": job["id"], "note": "Experimental: requiere KRAIBridge.lrplugin activo en Lightroom"}


def job_status(params):
    done = os.path.join(QUEUE, "..", "done", f"{params.get('id')}.json")
    if os.path.exists(done):
        with open(done, encoding="utf-8") as f:
            return {"done": True, **json.load(f)}
    return {"done": False}


ACTIONS = {"find": find, "open_catalog": open_catalog, "queue_export": queue_export, "job_status": job_status}
