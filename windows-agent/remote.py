"""Control remoto en vivo: envía la pantalla por partes (JPEG) y aplica ratón/teclado del visor."""
import asyncio
import time

import actions
from recorder import watcher

IDLE_LIMIT = 180  # segundos sin señal del visor: se corta solo


class Remote:
    def __init__(self, agent):
        self.agent = agent
        self.task = None
        self.session = None
        self.cfg = {}
        self.scale = 1.0
        self.last_seen = 0.0

    def start(self, msg):
        self.stop()
        self.session, self.last_seen = msg.get("session"), time.time()
        self.cfg = {"fps": max(1, min(int(msg.get("fps", 4)), 10)), "quality": int(msg.get("quality", 50)),
                    "max_width": int(msg.get("max_width", 1280))}
        self.task = asyncio.create_task(self._loop())
        print("Control remoto INICIADO desde KRAI Central")

    def stop(self):
        if self.task:
            self.task.cancel()
            self.task = None
            print("Control remoto terminado")

    def configure(self, msg):
        for k in ("fps", "quality", "max_width"):
            if k in msg:
                self.cfg[k] = int(msg[k])
        self.last_seen = time.time()

    async def _loop(self):
        while True:
            t0 = time.time()
            if t0 - self.last_seen > IDLE_LIMIT:
                self.stop()
                return
            try:
                shot = await asyncio.to_thread(actions.screenshot, {"max_width": self.cfg["max_width"], "quality": self.cfg["quality"]})
                self.scale = shot["scale"] or 1.0
                await self.agent.send({"type": "frame", "session": self.session, **shot})
            except actions.ActionError as e:
                await self.agent.send({"type": "frame", "session": self.session, "error": str(e)})
                await asyncio.sleep(3)
            await asyncio.sleep(max(0.05, 1 / self.cfg["fps"] - (time.time() - t0)))

    async def handle_input(self, ev):
        self.last_seen = time.time()
        if self.agent.stopped or not self.task:
            return
        await asyncio.to_thread(self._apply, ev)

    def _apply(self, ev):
        g = actions._gui()
        g.PAUSE = 0
        watcher.mark_synthetic()
        k = ev.get("kind")
        xy = (int(ev.get("x", 0) / self.scale), int(ev.get("y", 0) / self.scale)) if "x" in ev else None
        btn = ev.get("button", "left")
        if k == "move" and xy:
            g.moveTo(*xy)
        elif k == "down":
            g.mouseDown(*(xy or ()), button=btn)
        elif k == "up":
            g.mouseUp(*(xy or ()), button=btn)
        elif k == "click":
            g.click(*(xy or ()), clicks=2 if ev.get("double") else 1, button=btn)
        elif k == "scroll":
            g.scroll(int(ev.get("dy", 0)) * 120, *(xy or ()))
        elif k == "key":
            g.press(ev["key"])
        elif k == "hotkey":
            g.hotkey(*ev.get("keys", []))
        elif k == "text":
            actions.type_text({"text": ev.get("text", "")})
        watcher.mark_synthetic()
