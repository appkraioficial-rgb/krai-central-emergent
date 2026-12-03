import React, { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useAuth } from "@clerk/react";
import { ArrowLeft, Keyboard, Loader2, Maximize, MousePointer2, Send } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { BACKEND_URL, useFetch } from "@/lib/api";

const KEYMAP: Record<string, string> = {
  Enter: "enter", Backspace: "backspace", Tab: "tab", Escape: "esc", Delete: "delete", Home: "home", End: "end",
  PageUp: "pageup", PageDown: "pagedown", ArrowLeft: "left", ArrowRight: "right", ArrowUp: "up", ArrowDown: "down",
  Insert: "insert", " ": "space",
};
const MODS = ["Control", "Shift", "Alt", "Meta", "AltGraph", "CapsLock"];
const QUICK = [["Enter", ["enter"]], ["Esc", ["esc"]], ["Tab", ["tab"]], ["Borrar", ["backspace"]], ["Ctrl+C", ["ctrl", "c"]],
  ["Ctrl+V", ["ctrl", "v"]], ["Ctrl+Z", ["ctrl", "z"]], ["Alt+Tab", ["alt", "tab"]], ["Win", ["win"]]] as [string, string[]][];

function useRemote(deviceId: string) {
  const { getToken } = useAuth();
  const ws = useRef<WebSocket | null>(null);
  const [frame, setFrame] = useState<any>(null);
  const [status, setStatus] = useState("Conectando…");
  useEffect(() => {
    let closed = false;
    (async () => {
      const token = await getToken();
      const sock = new WebSocket(`${BACKEND_URL.replace(/^http/, "ws")}/api/remote/ws?token=${token}&device_id=${deviceId}`);
      ws.current = sock;
      sock.onmessage = (m) => {
        const ev = JSON.parse(m.data);
        if (ev.type === "frame") { ev.error ? setStatus(ev.error) : (setFrame(ev), setStatus("")); }
        if (ev.type === "ended") setStatus(ev.reason || "Sesión terminada");
      };
      sock.onclose = () => { if (!closed) setStatus((s) => s || "Conexión cerrada"); };
    })();
    return () => { closed = true; ws.current?.close(); };
  }, [deviceId, getToken]);
  const send = useCallback((msg: any) => { if (ws.current?.readyState === 1) ws.current.send(JSON.stringify(msg)); }, []);
  const input = useCallback((event: any) => send({ type: "input", event }), [send]);
  return { frame, status, input, send };
}

export default function RemoteControl() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const { data: devices } = useFetch<any[]>("/devices");
  const { frame, status, input, send } = useRemote(id);
  const box = useRef<HTMLDivElement>(null);
  const img = useRef<HTMLImageElement>(null);
  const lastMove = useRef(0);
  const [text, setText] = useState("");
  const [quality, setQuality] = useState("normal");
  const dev = devices?.find((d) => d.id === id);

  const pos = (cx: number, cy: number) => {
    const r = img.current!.getBoundingClientRect();
    return { x: Math.round(((cx - r.left) / r.width) * frame.width), y: Math.round(((cy - r.top) / r.height) * frame.height) };
  };
  const btn = (b: number) => (b === 2 ? "right" : b === 1 ? "middle" : "left");
  const onKey = (e: React.KeyboardEvent) => {
    if (MODS.includes(e.key)) return;
    e.preventDefault();
    const mods = [e.ctrlKey && "ctrl", e.altKey && "alt", e.metaKey && "win", e.shiftKey && e.key.length > 1 && "shift"].filter(Boolean) as string[];
    const key = KEYMAP[e.key] || (/^F\d+$/.test(e.key) ? e.key.toLowerCase() : e.key.length === 1 ? e.key : "");
    if (!key) return;
    if (mods.length) input({ kind: "hotkey", keys: [...mods, key.toLowerCase()] });
    else if (key.length === 1) input({ kind: "text", text: key });
    else input({ kind: "key", key });
  };
  const setQ = (v: string) => {
    setQuality(v);
    send({ type: "config", ...({ baja: { fps: 2, quality: 35, max_width: 960 }, normal: { fps: 4, quality: 50, max_width: 1280 }, alta: { fps: 6, quality: 70, max_width: 1920 } } as any)[v] });
  };
  return (
    <div className="-m-4 sm:-m-6 lg:-m-8">
      <div className="flex flex-wrap items-center gap-2 px-4 py-3 border-b border-[#222B3D] bg-[#0E1117]">
        <Button variant="outline" size="icon" onClick={() => navigate(-1)} aria-label="Volver" data-testid="remote-back-btn"><ArrowLeft className="h-4 w-4" /></Button>
        <div className="mr-auto">
          <p className="eyebrow">Control remoto</p>
          <p className="font-display font-bold" data-testid="remote-device-name">{dev?.name || "PC"}</p>
        </div>
        <Select value={quality} onValueChange={setQ}>
          <SelectTrigger className="w-32 h-9" data-testid="remote-quality-select"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value="baja">Calidad baja</SelectItem><SelectItem value="normal">Normal</SelectItem><SelectItem value="alta">Alta</SelectItem></SelectContent>
        </Select>
        <Button variant="outline" size="icon" aria-label="Pantalla completa" data-testid="remote-fullscreen-btn" onClick={() => box.current?.requestFullscreen?.()}><Maximize className="h-4 w-4" /></Button>
      </div>
      <div ref={box} tabIndex={0} onKeyDown={onKey} className="relative bg-black outline-none focus:ring-2 focus:ring-[#C6F432]/60 min-h-[50vh] grid place-items-center" data-testid="remote-screen">
        {frame ? (
          <img ref={img} src={`data:image/jpeg;base64,${frame.image}`} alt="Pantalla remota" draggable={false} data-testid="remote-frame"
            className="max-h-[calc(100vh-14rem)] w-auto max-w-full select-none touch-none cursor-crosshair"
            onContextMenu={(e) => e.preventDefault()}
            onPointerDown={(e) => { box.current?.focus(); input({ kind: "down", button: btn(e.button), ...pos(e.clientX, e.clientY) }); }}
            onPointerUp={(e) => input({ kind: "up", button: btn(e.button), ...pos(e.clientX, e.clientY) })}
            onPointerMove={(e) => { const t = Date.now(); if (t - lastMove.current > 60) { lastMove.current = t; input({ kind: "move", ...pos(e.clientX, e.clientY) }); } }}
            onDoubleClick={(e) => input({ kind: "click", double: true, ...pos(e.clientX, e.clientY) })}
            onWheel={(e) => input({ kind: "scroll", dy: e.deltaY > 0 ? -3 : 3, ...pos(e.clientX, e.clientY) })} />
        ) : (
          <p className="font-mono text-sm text-slate-400 flex items-center gap-2 py-24" data-testid="remote-status">{!status.includes("Conect") ? null : <Loader2 className="h-4 w-4 animate-spin" />}{status || "Esperando imagen…"}</p>
        )}
        {frame && status && <p className="absolute top-2 left-2 telemetry text-[#FFB800] border-[#FFB800]/40 bg-black/70">{status}</p>}
      </div>
      <div className="p-4 space-y-3 bg-[#0E1117] border-t border-[#222B3D]">
        <p className="text-xs text-slate-500 flex items-center gap-2"><MousePointer2 className="h-3.5 w-3.5" />Haz clic en la imagen para manejar el ratón; con el foco en la pantalla, tu teclado escribe en el PC. En el móvil usa la caja de texto y los atajos.</p>
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (text) { input({ kind: "text", text }); setText(""); } }}>
          <Input value={text} onChange={(e) => setText(e.target.value)} placeholder="Escribir en el PC remoto" data-testid="remote-text-input" />
          <Button type="submit" className="bg-[#C6F432] text-[#090A0C]" data-testid="remote-text-send-btn"><Send className="h-4 w-4" /></Button>
        </form>
        <div className="flex flex-wrap gap-2" data-testid="remote-quick-keys">
          <Keyboard className="h-4 w-4 text-slate-500 self-center" />
          {QUICK.map(([label, keys]) => (
            <Button key={label} variant="outline" size="sm" data-testid={`remote-key-${label}`}
              onClick={() => input(keys.length > 1 ? { kind: "hotkey", keys } : { kind: "key", key: keys[0] })}>{label}</Button>
          ))}
          <Button variant="outline" size="sm" data-testid="remote-right-click-btn" onClick={() => input({ kind: "click", button: "right" })}>Clic derecho</Button>
        </div>
      </div>
    </div>
  );
}
