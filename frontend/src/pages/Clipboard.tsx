import React, { useState } from "react";
import { ClipboardPaste, Copy, ImagePlus, Link2, Monitor, Send, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { PageHeader } from "@/components/Layout";
import { Empty } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { errMsg, fmtDate, useApi, useFetch } from "@/lib/api";
import { useLiveEvent } from "@/lib/live";
import { useDownload } from "./Cloud";

export default function Clipboard() {
  const api = useApi();
  const download = useDownload();
  const { data, setData } = useFetch<any[]>("/clipboard");
  const { data: devices } = useFetch<any[]>("/devices");
  const [text, setText] = useState("");
  const [dev, setDev] = useState("");
  useLiveEvent((ev) => { if (ev.type === "clipboard") setData((d) => [ev.item, ...(d || []).filter((x) => x.id !== ev.item.id)]); });
  const run = async (fn: () => Promise<any>, ok?: string) => { try { await fn(); if (ok) toast.success(ok); } catch (e) { toast.error(errMsg(e)); } };
  const online = (devices || []).filter((d) => d.online);
  return (
    <div>
      <PageHeader eyebrow="Entre dispositivos" title="Portapapeles" />
      <div className="grid lg:grid-cols-3 gap-4 mb-6">
        <div className="panel p-5 lg:col-span-2">
          <Textarea value={text} onChange={(e) => setText(e.target.value)} placeholder="Pega aquí texto o un enlace" rows={3} data-testid="clipboard-text-input" />
          <div className="flex flex-wrap gap-2 mt-3">
            <Button className="bg-[#C6F432] text-[#090A0C]" disabled={!text.trim()} data-testid="clipboard-add-btn"
              onClick={() => run(async () => { await api.post("/clipboard", { text }); setText(""); }, "Compartido")}><Send className="h-4 w-4 mr-1" />Compartir</Button>
            <Button variant="outline" data-testid="clipboard-paste-device-btn"
              onClick={() => run(async () => { setText(await navigator.clipboard.readText()); })}><ClipboardPaste className="h-4 w-4 mr-1" />Pegar de este dispositivo</Button>
            <label className="h-9 px-3 rounded-md border border-input text-sm flex items-center gap-1 cursor-pointer hover:bg-accent" data-testid="clipboard-image-btn">
              <ImagePlus className="h-4 w-4" />Imagen
              <input type="file" accept="image/*" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) run(async () => { const fd = new FormData(); fd.append("file", f); await api.post("/clipboard/image", fd); }, "Imagen compartida"); }} />
            </label>
          </div>
        </div>
        <div className="panel p-5">
          <p className="eyebrow mb-3">PC</p>
          <Select value={dev} onValueChange={setDev}>
            <SelectTrigger data-testid="clipboard-device-select"><SelectValue placeholder="Elige un PC encendido" /></SelectTrigger>
            <SelectContent>{online.map((d) => <SelectItem key={d.id} value={d.id}>{d.name}</SelectItem>)}</SelectContent>
          </Select>
          <Button variant="outline" className="w-full mt-3" disabled={!dev} data-testid="clipboard-from-pc-btn"
            onClick={() => run(() => api.post("/clipboard/from-pc", { device_id: dev }), "Traído del PC")}><Monitor className="h-4 w-4 mr-1" />Traer su portapapeles</Button>
        </div>
      </div>
      {data && data.length === 0 && <Empty title="Nada compartido todavía" />}
      <div className="space-y-3" data-testid="clipboard-list">
        {(data || []).map((c) => (
          <div key={c.id} className="panel p-4 flex gap-3 items-start" data-testid={`clipboard-item-${c.id}`}>
            {c.kind === "link" ? <Link2 className="h-4 w-4 text-[#00E5FF] mt-1" /> : c.kind === "image" ? <ImagePlus className="h-4 w-4 text-[#C6F432] mt-1" /> : <Copy className="h-4 w-4 text-slate-500 mt-1" />}
            <div className="flex-1 min-w-0">
              {c.kind === "link" ? <a href={c.text} target="_blank" rel="noreferrer" className="text-[#00E5FF] break-all text-sm">{c.text}</a>
                : c.kind === "image" ? <button className="text-sm underline" onClick={() => download({ id: c.file_id, name: c.text })}>{c.text}</button>
                : <p className="text-sm whitespace-pre-wrap break-words">{c.text}</p>}
              <p className="font-mono text-[10px] text-slate-500 mt-1">{c.source} · {fmtDate(c.created_at)}</p>
            </div>
            {c.kind !== "image" && <button aria-label="Copiar aquí" data-testid={`clipboard-copy-${c.id}`} onClick={() => run(() => navigator.clipboard.writeText(c.text), "Copiado")}><Copy className="h-4 w-4 text-slate-400" /></button>}
            {c.kind !== "image" && <button aria-label="Enviar al PC" disabled={!dev} data-testid={`clipboard-to-pc-${c.id}`} onClick={() => run(() => api.post(`/clipboard/${c.id}/to-pc`, { device_id: dev }), "Copiado en el PC")}><Monitor className={`h-4 w-4 ${dev ? "text-slate-400" : "text-slate-700"}`} /></button>}
            <button aria-label="Borrar" data-testid={`clipboard-delete-${c.id}`} onClick={() => run(async () => { await api.delete(`/clipboard/${c.id}`); setData((d) => (d || []).filter((x) => x.id !== c.id)); })}><Trash2 className="h-4 w-4 text-slate-500" /></button>
          </div>
        ))}
      </div>
    </div>
  );
}
