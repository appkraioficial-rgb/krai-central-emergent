import React, { useEffect, useRef, useState } from "react";
import { Camera, Loader2, Monitor, Pencil, Save, Square, Undo2, Upload } from "lucide-react";
import { toast } from "sonner";
import { PageHeader } from "@/components/Layout";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { errMsg, reqId, useApi, useFetch } from "@/lib/api";
import { PcPathDialog } from "./Cloud";

const COLORS = ["#C6F432", "#FF3366", "#00E5FF", "#FFB800", "#FFFFFF"];
type Shape = { tool: "pen" | "rect"; color: string; pts: number[][] };

function useAnnotator(img: HTMLImageElement | null) {
  const canvas = useRef<HTMLCanvasElement>(null);
  const [shapes, setShapes] = useState<Shape[]>([]);
  const drawing = useRef<Shape | null>(null);
  const redraw = (list: Shape[]) => {
    const c = canvas.current;
    if (!c || !img) return;
    const ctx = c.getContext("2d")!;
    ctx.drawImage(img, 0, 0, c.width, c.height);
    ctx.lineWidth = Math.max(3, c.width / 300);
    ctx.lineCap = "round";
    for (const s of list) {
      ctx.strokeStyle = s.color;
      ctx.beginPath();
      if (s.tool === "rect" && s.pts.length > 1) {
        const [a, b] = [s.pts[0], s.pts[s.pts.length - 1]];
        ctx.strokeRect(a[0], a[1], b[0] - a[0], b[1] - a[1]);
      } else {
        s.pts.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
        ctx.stroke();
      }
    }
  };
  useEffect(() => {
    if (img && canvas.current) {
      canvas.current.width = img.naturalWidth;
      canvas.current.height = img.naturalHeight;
      setShapes([]);
      redraw([]);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [img]);
  const pos = (e: React.PointerEvent) => {
    const r = canvas.current!.getBoundingClientRect();
    return [((e.clientX - r.left) / r.width) * canvas.current!.width, ((e.clientY - r.top) / r.height) * canvas.current!.height];
  };
  const handlers = (tool: Shape["tool"], color: string) => ({
    onPointerDown: (e: React.PointerEvent) => { (e.target as Element).setPointerCapture(e.pointerId); drawing.current = { tool, color, pts: [pos(e)] }; },
    onPointerMove: (e: React.PointerEvent) => { if (drawing.current) { drawing.current.pts.push(pos(e)); redraw([...shapes, drawing.current]); } },
    onPointerUp: () => { if (drawing.current) { const n = [...shapes, drawing.current]; setShapes(n); drawing.current = null; redraw(n); } },
  });
  const undo = () => { const n = shapes.slice(0, -1); setShapes(n); redraw(n); };
  const toBlob = () => new Promise<Blob>((res) => canvas.current!.toBlob((b) => res(b!), "image/png"));
  return { canvas, handlers, undo, toBlob, count: shapes.length };
}

export default function Capture() {
  const api = useApi();
  const { data: devices } = useFetch<any[]>("/devices");
  const [dev, setDev] = useState("");
  const [img, setImg] = useState<HTMLImageElement | null>(null);
  const [tool, setTool] = useState<"pen" | "rect">("pen");
  const [color, setColor] = useState(COLORS[1]);
  const [busy, setBusy] = useState(false);
  const [sendOpen, setSendOpen] = useState(false);
  const a = useAnnotator(img);
  const loadBlob = (b: Blob) => { const i = new Image(); i.onload = () => setImg(i); i.src = URL.createObjectURL(b); };
  const capture = async () => {
    setBusy(true);
    try {
      const r = await api.post(`/devices/${dev}/command`, { action: "screenshot", params: { max_width: 1920, quality: 85 }, request_id: reqId() });
      loadBlob((await api.get(`/screenshots/${r.data.shot_id}`, { responseType: "blob" })).data);
    } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const saveCloud = async () => {
    const fd = new FormData();
    fd.append("file", await a.toBlob(), `captura-${new Date().toISOString().slice(0, 16).replace(/[:T]/g, "-")}.png`);
    fd.append("folder", "/Capturas");
    return (await api.post("/cloud/upload", fd)).data;
  };
  return (
    <div>
      <PageHeader eyebrow="Archivos" title="Capturar pantalla" />
      <div className="panel p-4 flex flex-wrap gap-2 items-center mb-4">
        <Select value={dev} onValueChange={setDev}>
          <SelectTrigger className="w-56" data-testid="capture-device-select"><SelectValue placeholder="PC a capturar" /></SelectTrigger>
          <SelectContent>{(devices || []).filter((d) => d.online).map((d) => <SelectItem key={d.id} value={d.id}>{d.name}</SelectItem>)}</SelectContent>
        </Select>
        <Button onClick={capture} disabled={!dev || busy} className="bg-[#C6F432] text-[#090A0C]" data-testid="capture-take-btn">
          {busy ? <Loader2 className="h-4 w-4 mr-1 animate-spin" /> : <Camera className="h-4 w-4 mr-1" />}Capturar
        </Button>
        <label className="h-10 px-3 rounded-md border border-input text-sm flex items-center gap-1 cursor-pointer" data-testid="capture-upload-btn">
          <Upload className="h-4 w-4" />Usar una imagen
          <input type="file" accept="image/*" hidden onChange={(e) => e.target.files?.[0] && loadBlob(e.target.files[0])} />
        </label>
      </div>
      {img ? (
        <>
          <div className="flex flex-wrap gap-2 items-center mb-3" data-testid="annotate-toolbar">
            <Button variant={tool === "pen" ? "default" : "outline"} size="sm" onClick={() => setTool("pen")} data-testid="annotate-pen-btn"><Pencil className="h-4 w-4 mr-1" />Lápiz</Button>
            <Button variant={tool === "rect" ? "default" : "outline"} size="sm" onClick={() => setTool("rect")} data-testid="annotate-rect-btn"><Square className="h-4 w-4 mr-1" />Recuadro</Button>
            {COLORS.map((c) => <button key={c} aria-label={`Color ${c}`} onClick={() => setColor(c)} className={`h-7 w-7 rounded-full border-2 ${color === c ? "border-white" : "border-transparent"}`} style={{ background: c }} />)}
            <Button variant="outline" size="sm" onClick={a.undo} disabled={!a.count} data-testid="annotate-undo-btn"><Undo2 className="h-4 w-4" /></Button>
            <div className="flex-1" />
            <Button size="sm" className="bg-[#C6F432] text-[#090A0C]" data-testid="capture-save-cloud-btn"
              onClick={async () => { try { await saveCloud(); toast.success("Guardada en Mi nube / Capturas"); } catch (e) { toast.error(errMsg(e)); } }}><Save className="h-4 w-4 mr-1" />Guardar en Mi nube</Button>
            <Button size="sm" variant="outline" onClick={() => setSendOpen(true)} data-testid="capture-send-pc-btn"><Monitor className="h-4 w-4 mr-1" />Enviar a un PC</Button>
          </div>
          <canvas ref={a.canvas} {...a.handlers(tool, color)} className="w-full rounded-lg border border-[#222B3D] touch-none cursor-crosshair bg-black" data-testid="annotate-canvas" />
        </>
      ) : (
        <div className="terminal text-center py-20">Captura un PC o sube una imagen para anotarla.</div>
      )}
      <PcPathDialog open={sendOpen} onClose={() => setSendOpen(false)} title="Enviar la captura a un PC" pathLabel="Carpeta de destino, p. ej. C:\Users\yo\Desktop"
        onSubmit={async (d: string, p: string) => { try { const f = await saveCloud(); await api.post(`/cloud/${f.id}/to-pc`, { device_id: d, path: p }); toast.success("Enviando al PC"); } catch (e) { toast.error(errMsg(e)); } }} />
    </div>
  );
}
