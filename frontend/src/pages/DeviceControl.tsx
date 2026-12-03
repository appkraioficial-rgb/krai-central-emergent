import React, { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowUp, Camera, MousePointer2, Copy, File, Folder, FolderInput, Loader2, Play, RefreshCw, Send, Trash2, X } from "lucide-react";
import { toast } from "sonner";
import { PageHeader } from "@/components/Layout";
import { OnlineDot, Shot, StatusBadge } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { errMsg, fmtDate, fmtSize, reqId, useApi, useFetch } from "@/lib/api";
import { useLiveEvent } from "@/lib/live";

function useCommand(deviceId: string) {
  const api = useApi();
  return useCallback(async (action: string, params: any = {}, confirmed = false) => {
    const r = await api.post(`/devices/${deviceId}/command`, { action, params, request_id: reqId(), confirmed });
    return r.data;
  }, [api, deviceId]);
}

type FileOp = { kind: "copy" | "move" | "send" | "delete"; entry: any } | null;

function FileOpDialog({ op, onClose, deviceId, devices, done }: any) {
  const api = useApi();
  const cmd = useCommand(deviceId);
  const [dst, setDst] = useState("");
  const [dstDev, setDstDev] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => { setDst(op?.entry ? op.entry.path.replace(/[^\\/]+$/, "") : ""); }, [op]);
  if (!op) return null;
  const titles: any = { copy: "Copiar", move: "Mover", send: "Enviar a otro PC", delete: "Borrar" };
  const go = async () => {
    setBusy(true);
    try {
      if (op.kind === "delete") await cmd("delete", { path: op.entry.path }, true);
      else if (op.kind === "send") {
        const name = op.entry.name;
        const sep = dst.includes("/") && !dst.includes("\\") ? "/" : "\\";
        await api.post("/transfers", { src_device: deviceId, src_path: op.entry.path, dst_device: dstDev, dst_path: dst.replace(/[\\/]?$/, sep) + name });
        toast.success("Transferencia iniciada");
      } else await cmd(op.kind, { src: op.entry.path, dst });
      if (op.kind !== "send") toast.success(`${titles[op.kind]}: hecho`);
      done();
      onClose();
    } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  return (
    <Dialog open onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="bg-[#0E1117] border-[#222B3D]">
        <DialogHeader><DialogTitle>{titles[op.kind]}: {op.entry.name}</DialogTitle></DialogHeader>
        {op.kind === "delete" ? (
          <p className="text-sm text-slate-300">Esto borra <code className="text-[#FF3366]">{op.entry.path}</code> del PC. No se puede deshacer.</p>
        ) : (
          <div className="space-y-3">
            {op.kind === "send" && (
              <Select value={dstDev} onValueChange={setDstDev}>
                <SelectTrigger data-testid="transfer-target-device-select"><SelectValue placeholder="PC de destino" /></SelectTrigger>
                <SelectContent>{devices.filter((d: any) => d.id !== deviceId && d.online).map((d: any) => <SelectItem key={d.id} value={d.id}>{d.name}</SelectItem>)}</SelectContent>
              </Select>
            )}
            <Input value={dst} onChange={(e) => setDst(e.target.value)} placeholder="Carpeta de destino" data-testid="file-op-destination-input" />
          </div>
        )}
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Cancelar</Button>
          <Button onClick={go} disabled={busy || (op.kind === "send" && !dstDev)} data-testid="file-op-confirm-btn"
            className={op.kind === "delete" ? "bg-[#FF3366] text-white" : "bg-[#C6F432] text-[#090A0C]"}>
            {busy && <Loader2 className="h-4 w-4 mr-2 animate-spin" />}{op.kind === "delete" ? "Sí, borrar" : "Confirmar"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function FilesTab({ deviceId, devices }: { deviceId: string; devices: any[] }) {
  const cmd = useCommand(deviceId);
  const [path, setPath] = useState("");
  const [input, setInput] = useState("");
  const [listing, setListing] = useState<any>(null);
  const [loading, setLoading] = useState(false);
  const [op, setOp] = useState<FileOp>(null);
  const load = useCallback(async (p: string) => {
    setLoading(true);
    try {
      const d = await cmd("list_dir", { path: p });
      setListing(d); setPath(d.path); setInput(d.path);
    } catch (e) { toast.error(errMsg(e)); } finally { setLoading(false); }
  }, [cmd]);
  useEffect(() => { load(""); }, [load]);
  return (
    <div className="panel p-4 sm:p-5">
      <form className="flex gap-2 mb-4" onSubmit={(e) => { e.preventDefault(); load(input); }}>
        <Button type="button" variant="outline" size="icon" onClick={() => load(listing?.parent ?? "")} disabled={!path} aria-label="Subir" data-testid="file-explorer-up-btn"><ArrowUp className="h-4 w-4" /></Button>
        <Input value={input} onChange={(e) => setInput(e.target.value)} className="font-mono text-xs" placeholder="C:\Users\…" data-testid="file-explorer-path-input" />
        <Button type="submit" variant="outline" size="icon" aria-label="Ir" data-testid="file-explorer-go-btn">{loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />}</Button>
      </form>
      <div className="divide-y divide-[#1B2232] max-h-[60vh] overflow-auto" data-testid="file-explorer-table">
        {(listing?.entries || []).map((e: any) => (
          <div key={e.path} className="flex items-center gap-3 py-2 px-1 group hover:bg-[#141822] rounded">
            <button className="flex items-center gap-3 flex-1 min-w-0 text-left" onClick={() => e.is_dir && load(e.path)} data-testid={`file-entry-${e.name}`}>
              {e.is_dir ? <Folder className="h-4 w-4 text-[#C6F432] shrink-0" /> : <File className="h-4 w-4 text-slate-500 shrink-0" />}
              <span className="truncate text-sm">{e.name}</span>
            </button>
            <span className="hidden sm:block font-mono text-[11px] text-slate-500 w-20 text-right">{fmtSize(e.size)}</span>
            <span className="hidden md:block font-mono text-[11px] text-slate-500 w-32">{e.modified || ""}</span>
            {path && (
              <div className="flex gap-1 sm:opacity-0 group-hover:opacity-100 transition-opacity">
                <button className="p-1.5 hover:text-[#C6F432]" aria-label="Copiar" onClick={() => setOp({ kind: "copy", entry: e })} data-testid={`file-copy-btn-${e.name}`}><Copy className="h-3.5 w-3.5" /></button>
                <button className="p-1.5 hover:text-[#C6F432]" aria-label="Mover" onClick={() => setOp({ kind: "move", entry: e })} data-testid={`file-move-btn-${e.name}`}><FolderInput className="h-3.5 w-3.5" /></button>
                {!e.is_dir && <button className="p-1.5 hover:text-[#00E5FF]" aria-label="Enviar a otro PC" onClick={() => setOp({ kind: "send", entry: e })} data-testid={`file-send-btn-${e.name}`}><Send className="h-3.5 w-3.5" /></button>}
                <button className="p-1.5 hover:text-[#FF3366]" aria-label="Borrar" onClick={() => setOp({ kind: "delete", entry: e })} data-testid={`file-delete-btn-${e.name}`}><Trash2 className="h-3.5 w-3.5" /></button>
              </div>
            )}
          </div>
        ))}
        {listing && listing.entries.length === 0 && <p className="text-sm text-slate-500 py-6 text-center">Carpeta vacía</p>}
      </div>
      <FileOpDialog op={op} onClose={() => setOp(null)} deviceId={deviceId} devices={devices} done={() => load(path)} />
    </div>
  );
}

function AppsTab({ deviceId }: { deviceId: string }) {
  const cmd = useCommand(deviceId);
  const [procs, setProcs] = useState<any[]>([]);
  const [filter, setFilter] = useState("");
  const [target, setTarget] = useState("");
  const load = useCallback(async () => {
    try { setProcs((await cmd("list_processes")).processes); } catch (e) { toast.error(errMsg(e)); }
  }, [cmd]);
  useEffect(() => { load(); }, [load]);
  const run = async (fn: () => Promise<any>, ok: string) => { try { await fn(); toast.success(ok); setTimeout(load, 800); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <div className="grid lg:grid-cols-3 gap-4">
      <div className="panel p-5">
        <p className="eyebrow mb-3">Abrir aplicación</p>
        <form onSubmit={(e) => { e.preventDefault(); run(() => cmd("open_app", { target }), "Aplicación abierta"); }} className="space-y-3">
          <Input value={target} onChange={(e) => setTarget(e.target.value)} placeholder="lightroom, notepad o ruta .exe" data-testid="app-open-input" />
          <Button type="submit" className="w-full bg-[#C6F432] text-[#090A0C]" disabled={!target} data-testid="app-open-btn"><Play className="h-4 w-4 mr-2" />Abrir</Button>
        </form>
        <Button variant="outline" className="w-full mt-3" onClick={() => run(() => cmd("check_program", { name: target }).then((r) => toast(r.found ? `Instalado: ${r.path}` : "No encontrado en este PC")), "Comprobado")} disabled={!target} data-testid="app-check-btn">¿Está instalado?</Button>
      </div>
      <div className="panel p-5 lg:col-span-2">
        <div className="flex gap-2 mb-3">
          <Input value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="Filtrar procesos" data-testid="process-filter-input" />
          <Button variant="outline" size="icon" onClick={load} aria-label="Refrescar" data-testid="process-refresh-btn"><RefreshCw className="h-4 w-4" /></Button>
        </div>
        <div className="max-h-[55vh] overflow-auto divide-y divide-[#1B2232]" data-testid="process-list">
          {procs.filter((p) => (p.name || "").toLowerCase().includes(filter.toLowerCase())).map((p) => (
            <div key={p.pid} className="flex items-center gap-3 py-2 text-sm">
              <span className="font-mono text-[11px] text-slate-500 w-14">{p.pid}</span>
              <span className="flex-1 truncate">{p.name}</span>
              <span className="font-mono text-[11px] text-[#00E5FF] w-20 text-right">{p.mem_mb} MB</span>
              <button className="p-1.5 text-slate-500 hover:text-[#FF3366]" aria-label="Cerrar" data-testid={`process-kill-btn-${p.pid}`} onClick={() => run(() => cmd("close_app", { pid: p.pid }), `${p.name} cerrado`)}><X className="h-4 w-4" /></button>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

function ScreenTab({ deviceId }: { deviceId: string }) {
  const cmd = useCommand(deviceId);
  const { data: shots, reload } = useFetch<any[]>(`/screenshots?device_id=${deviceId}`);
  const [current, setCurrent] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const take = async () => {
    setBusy(true);
    try { const r = await cmd("screenshot", { max_width: 1600, quality: 70 }); setCurrent(r.shot_id); reload(); } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  const shown = current || shots?.[0]?.id;
  return (
    <div className="panel p-4 sm:p-5">
      <div className="flex justify-between items-center mb-4">
        <p className="eyebrow">Captura de pantalla</p>
        <Button onClick={take} disabled={busy} className="bg-[#C6F432] text-[#090A0C]" data-testid="screenshot-refresh-btn">
          {busy ? <Loader2 className="h-4 w-4 mr-2 animate-spin" /> : <Camera className="h-4 w-4 mr-2" />}Capturar ahora
        </Button>
      </div>
      {shown ? <Shot id={shown} className="w-full max-h-[65vh]" testid="screenshot-current" /> : <div className="terminal text-center py-16">Sin capturas todavía</div>}
      <div className="flex gap-2 mt-4 overflow-x-auto">
        {(shots || []).slice(0, 12).map((s) => (
          <button key={s.id} onClick={() => setCurrent(s.id)} className={`shrink-0 ${shown === s.id ? "ring-2 ring-[#C6F432] rounded-lg" : ""}`}><Shot id={s.id} className="h-16 w-28" /></button>
        ))}
      </div>
    </div>
  );
}

export function TransfersTab() {
  const { data, setData } = useFetch<any[]>("/transfers");
  useLiveEvent((ev) => {
    if (ev.type === "transfer") setData((d) => [ev.item, ...(d || []).filter((x) => x.id !== ev.item.id)]);
  });
  return (
    <div className="panel p-5 space-y-3" data-testid="transfer-list">
      {(data || []).length === 0 && <p className="text-sm text-slate-500">Sin transferencias. Usa el icono de enviar en Archivos.</p>}
      {(data || []).map((t) => (
        <div key={t.id} className="bg-[#141822] rounded-lg p-3">
          <div className="flex justify-between gap-2 text-sm"><span className="truncate font-mono text-xs">{t.src_path} → {t.dst_path}</span><StatusBadge status={t.status} /></div>
          <div className="h-1.5 bg-[#07080A] rounded mt-2 overflow-hidden"><div className="h-full bg-[#00E5FF] transition-[width]" style={{ width: `${t.size ? (100 * t.sent) / t.size : 0}%` }} /></div>
          <p className="font-mono text-[10px] text-slate-500 mt-1">{fmtSize(t.sent)} / {fmtSize(t.size)} · {fmtDate(t.created_at)} {t.sha256 ? "· SHA-256 verificado" : ""} {t.error || ""}</p>
        </div>
      ))}
    </div>
  );
}

export default function DeviceControl() {
  const { id } = useParams();
  const { data: devices, reload } = useFetch<any[]>("/devices");
  useLiveEvent((ev) => { if (ev.type === "device") reload(); });
  const dev = devices?.find((d) => d.id === id);
  if (!devices) return null;
  if (!dev) return <p>PC no encontrado.</p>;
  return (
    <div>
      <PageHeader eyebrow="Control del PC" title={dev.name}>
        <OnlineDot online={dev.online} />
        {dev.online && <Link to={`/remoto/${dev.id}`} className="h-10 px-4 rounded-lg bg-[#00E5FF] text-[#090A0C] font-semibold text-sm flex items-center gap-2" data-testid="device-remote-live-btn"><MousePointer2 className="h-4 w-4" />Control remoto en vivo</Link>}
      </PageHeader>
      {!dev.online && <div className="panel p-4 mb-4 border-[#FFB800]/40 text-sm text-[#FFB800]" data-testid="device-offline-banner">Este PC está apagado o sin el agente abierto. Las acciones fallarán hasta que se conecte.</div>}
      <Tabs defaultValue="files">
        <TabsList className="bg-[#0E1117] border border-[#222B3D] mb-4">
          <TabsTrigger value="files" data-testid="tab-files">Archivos</TabsTrigger>
          <TabsTrigger value="apps" data-testid="tab-apps">Aplicaciones</TabsTrigger>
          <TabsTrigger value="screen" data-testid="tab-screen">Pantalla</TabsTrigger>
          <TabsTrigger value="transfers" data-testid="tab-transfers">Envíos</TabsTrigger>
        </TabsList>
        <TabsContent value="files">{dev.online && <FilesTab deviceId={dev.id} devices={devices} />}</TabsContent>
        <TabsContent value="apps">{dev.online && <AppsTab deviceId={dev.id} />}</TabsContent>
        <TabsContent value="screen"><ScreenTab deviceId={dev.id} /></TabsContent>
        <TabsContent value="transfers"><TransfersTab /></TabsContent>
      </Tabs>
    </div>
  );
}
