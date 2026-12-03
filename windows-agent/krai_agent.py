"""KRAI Agent Next: agente de Windows para KRAI Central.
Uso:  KRAIAgentNext.exe                     (pide servidor y código la primera vez)
      KRAIAgentNext.exe --server URL --code 123456 --name "PC Estudio"
      KRAIAgentNext.exe --autostart on|off  (arrancar con Windows)
      KRAIAgentNext.exe --reset             (olvidar la vinculación)
"""
import argparse
import asyncio
import json
import os
import platform
import socket
import sys
import time
import urllib.request
from pathlib import Path

import websockets

import actions
from discovery import Responder
from recorder import watcher
from remote import Remote

VERSION = "1.0.0"
APP_ID = "KRAIAgentNext"  # nombre propio: no choca con agentes anteriores
CONF_DIR = Path(os.environ.get("APPDATA", Path.home())) / APP_ID if os.name == "nt" else Path.home() / ".krai-agent-next"
CONF_FILE = CONF_DIR / "config.json"
DONE_FILE = CONF_DIR / "executed.json"
INPUT_ACTIONS = {"mouse_click", "type_text", "hotkey", "scroll"}


def load_conf():
    return json.loads(CONF_FILE.read_text("utf-8")) if CONF_FILE.exists() else None


def save_conf(conf):
    CONF_DIR.mkdir(parents=True, exist_ok=True)
    CONF_FILE.write_text(json.dumps(conf, indent=2), "utf-8")


def pair(server, code, name):
    body = json.dumps({"code": code, "name": name or socket.gethostname(), "hostname": socket.gethostname(),
                       "os": f"{platform.system()} {platform.release()}"}).encode()
    req = urllib.request.Request(server.rstrip("/") + "/api/agent/pair", data=body, method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": f"{APP_ID}/{VERSION}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    conf = {"server": server.rstrip("/"), "device_id": data["device_id"], "device_key": data["device_key"], "name": data["name"]}
    save_conf(conf)
    print(f"Vinculado como '{data['name']}'.")
    return conf


def set_autostart(on: bool):
    if os.name != "nt":
        print("Solo disponible en Windows")
        return
    import winreg
    exe = sys.executable if getattr(sys, "frozen", False) else f'"{sys.executable}" "{Path(__file__).resolve()}"'
    key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE)
    if on:
        winreg.SetValueEx(key, APP_ID, 0, winreg.REG_SZ, f'"{exe}"' if getattr(sys, "frozen", False) else exe)
    else:
        try:
            winreg.DeleteValue(key, APP_ID)
        except FileNotFoundError:
            pass
    print("Arranque automático " + ("activado" if on else "desactivado"))


class Agent:
    def __init__(self, conf):
        self.conf = conf
        self.ws = None
        self.stopped = False
        self.tasks: set[asyncio.Task] = set()
        self.done = json.loads(DONE_FILE.read_text("utf-8")) if DONE_FILE.exists() else {}
        self.input_lock = asyncio.Lock()
        self.remote = Remote(self)

    def remember(self, cid, reply):
        self.done[cid] = reply
        if len(self.done) > 300:
            for k in list(self.done)[:-300]:
                self.done.pop(k)
        DONE_FILE.write_text(json.dumps({k: {**v, "data": {}} for k, v in self.done.items()}), "utf-8")

    async def send(self, msg):
        if self.ws:
            await self.ws.send(json.dumps(msg))

    async def handle(self, msg):
        cid, action, params = msg["id"], msg.get("action"), msg.get("params") or {}
        if cid in self.done:  # orden repetida: nunca se ejecuta dos veces
            await self.send({**self.done[cid], "type": "result", "id": cid})
            return
        reply = {"ok": False, "data": {}}
        try:
            if self.stopped:
                reply.update(error="Parada de emergencia activa", code="stopped")
            elif action in INPUT_ACTIONS and watcher.paused:
                reply.update(error="Pausado: el usuario está usando el PC", code="paused_user")
            else:
                if action in INPUT_ACTIONS:
                    async with self.input_lock:
                        watcher.mark_synthetic()
                        data = await asyncio.to_thread(actions.run, action, params)
                        watcher.mark_synthetic()
                else:
                    data = await asyncio.to_thread(actions.run, action, params)
                reply = {"ok": True, "data": data or {}}
        except actions.ActionError as e:
            reply.update(error=str(e), code=e.code)
        except Exception as e:
            reply.update(error=f"Error en el PC ({type(e).__name__}): {str(e)[:160]}")
        self.remember(cid, reply)
        await self.send({"type": "result", "id": cid, **reply})

    async def heartbeat(self):
        while True:
            await asyncio.sleep(20)
            await self.send({"type": "heartbeat", "stats": actions.quick_stats()})

    async def on_user_activity(self):
        await self.send({"type": "event", "event": "user_activity", "at": time.time()})

    async def session(self):
        url = self.conf["server"].replace("https://", "wss://").replace("http://", "ws://") + "/api/agent/ws"
        async with websockets.connect(url, max_size=16 * 1024 * 1024, ping_interval=25) as ws:
            self.ws = ws
            await ws.send(json.dumps({"type": "hello", "device_id": self.conf["device_id"], "key": self.conf["device_key"],
                                      "version": VERSION, "info": actions.sys_info({}), "plugins": actions.plugin_names()}))
            hb = asyncio.create_task(self.heartbeat())
            try:
                async for raw in ws:
                    msg = json.loads(raw)
                    t = msg.get("type")
                    if t == "error" and msg.get("error") == "unauthorized":
                        print("La clave de este PC fue anulada. Vuelve a vincularlo con --reset.")
                        sys.exit(2)
                    if t == "welcome":
                        self.stopped = bool(msg.get("stopped"))
                        print(f"Conectado a KRAI Central como '{msg.get('name')}'")
                    elif t == "command":
                        task = asyncio.create_task(self.handle(msg))
                        self.tasks.add(task)
                        task.add_done_callback(self.tasks.discard)
                    elif t == "remote_start":
                        self.remote.start(msg)
                    elif t == "remote_stop":
                        self.remote.stop()
                    elif t == "remote_config":
                        self.remote.configure(msg)
                    elif t == "remote_input":
                        asyncio.create_task(self.remote.handle_input(msg.get("event") or {}))
                    elif t == "stop":
                        self.remote.stop()
                        self.stopped = True
                        for task in list(self.tasks):
                            task.cancel()
                        print("PARADA DE EMERGENCIA recibida")
                    elif t == "resume":
                        self.stopped = False
                        watcher.paused = False
            finally:
                hb.cancel()
                self.remote.stop()
                self.ws = None

    async def run(self):
        loop = asyncio.get_running_loop()
        watcher.start(lambda: asyncio.run_coroutine_threadsafe(self.on_user_activity(), loop))
        delay = 2
        while True:
            try:
                await self.session()
                delay = 2
            except (OSError, websockets.WebSocketException) as e:
                print(f"Sin conexión ({e}). Reintentando en {delay}s…")
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60)


def main():
    ap = argparse.ArgumentParser(description="KRAI Agent Next")
    ap.add_argument("--server")
    ap.add_argument("--code")
    ap.add_argument("--name", default="")
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--autostart", choices=["on", "off"])
    a = ap.parse_args()
    if a.autostart:
        set_autostart(a.autostart == "on")
        return
    if a.reset and CONF_FILE.exists():
        CONF_FILE.unlink()
    conf = load_conf()
    if not conf and a.server and a.code:
        conf = pair(a.server, a.code, a.name)
    if not conf:
        conf = wait_for_pairing(a.name)
    Responder(conf.get("name", ""), paired=True).start()
    asyncio.run(Agent(conf).run())


def wait_for_pairing(name):
    """Sin vincular: escribe un código o acepta una invitación enviada desde KRAI Central (dispositivos cercanos)."""
    resp = Responder(name or socket.gethostname(), paired=False)
    resp.on_invite = lambda inv: print(f"\n>>> Solicitud para vincular este PC a KRAI Central {inv.get('from') or ''}\n"
                                       f"    Servidor: {inv.get('server')}\n    Escribe 's' y Enter para aceptar o 'n' para rechazar: ", end="", flush=True)
    resp.start()
    print("Este PC no está vinculado. Escribe un código de 6 dígitos o vincúlalo desde KRAI Central → Dispositivos cercanos.")
    while True:
        line = input("> ").strip().lower()
        try:
            if resp.invite and line in ("s", "si", "sí"):
                inv, resp.invite = resp.invite, None
                return pair(inv["server"], inv["code"], name)
            if resp.invite and line == "n":
                resp.invite = None
                print("Invitación rechazada.")
            elif line.isdigit() and len(line) == 6:
                server = input("Dirección de KRAI Central (https://…): ").strip()
                return pair(server, line, name)
        except Exception as e:
            print(f"No se pudo vincular: {e}")


if __name__ == "__main__":
    main()
