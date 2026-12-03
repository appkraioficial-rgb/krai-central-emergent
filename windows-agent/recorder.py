import threading
import time

SYNTHETIC_WINDOW = 0.8  # segundos tras una acción del agente en los que el input se considera suyo
ACTIVE_WINDOW = 20      # segundos tras la última acción en los que vigilamos al usuario


class Watcher:
    """Pausa el agente si el usuario toca el ratón o el teclado mientras trabaja."""

    def __init__(self):
        self.paused = False
        self.last_synthetic = 0.0
        self.notify = None

    def mark_synthetic(self):
        self.last_synthetic = time.time()

    def _on_input(self, *_):
        t = time.time()
        if recorder.active:
            return
        if self.last_synthetic and t - self.last_synthetic > SYNTHETIC_WINDOW and t - self.last_synthetic < ACTIVE_WINDOW and not self.paused:
            self.paused = True
            if self.notify:
                self.notify()

    def start(self, notify):
        self.notify = notify
        try:
            from pynput import keyboard, mouse
        except Exception:
            print("Aviso: sin vigilancia de ratón/teclado (pynput no disponible)")
            return
        try:
            mouse.Listener(on_move=self._on_input, on_click=self._on_input, on_scroll=self._on_input, daemon=True).start()
            keyboard.Listener(on_press=self._on_input, daemon=True).start()
        except Exception as e:
            print(f"Aviso: vigilancia desactivada ({e})")


class Recorder:
    """Graba clics, teclas y ventana activa para el modo enseñar."""

    def __init__(self):
        self.active = False
        self.events = []
        self.t0 = 0.0
        self._text = ""
        self._listeners = []

    def _flush_text(self):
        if self._text:
            self.events.append({"t": round(time.time() - self.t0, 2), "kind": "text", "text": self._text})
            self._text = ""

    def _click(self, x, y, button, pressed):
        if not pressed:
            return
        from actions import foreground_title
        self._flush_text()
        self.events.append({"t": round(time.time() - self.t0, 2), "kind": "click", "x": x, "y": y,
                            "button": str(button).split(".")[-1], "window": foreground_title()})

    def _key(self, key):
        ch = getattr(key, "char", None)
        if ch and ch.isprintable():
            self._text += ch
        else:
            self._flush_text()
            from actions import foreground_title
            self.events.append({"t": round(time.time() - self.t0, 2), "kind": "key", "key": str(key).replace("Key.", ""),
                                "window": foreground_title()})

    def start(self):
        from pynput import keyboard, mouse
        self.events, self.t0, self._text, self.active = [], time.time(), "", True
        self._listeners = [mouse.Listener(on_click=self._click, daemon=True), keyboard.Listener(on_press=self._key, daemon=True)]
        for li in self._listeners:
            li.start()

    def stop(self):
        self._flush_text()
        for li in self._listeners:
            li.stop()
        self.active = False
        return self.events[:2000]


watcher = Watcher()
recorder = Recorder()
_lock = threading.Lock()
