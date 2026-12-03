import React, { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Camera, ClipboardList, Cloud, CloudUpload, Download, Folder, FolderPlus, HardDriveDownload, Loader2, Monitor, Trash2, Upload } from "lucide-react";
import { toast } from "sonner";
import { PageHeader } from "@/components/Layout";
import { Empty } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { errMsg, fmtDate, fmtSize, useApi, useFetch } from "@/lib/api";

const HUB = [
  { to: "/nube", icon: Cloud, title: "Mi nube", text: "Explora y organiza tus archivos guardados en la nube.", id: "cloud" },
  { to: "/envios", icon: CloudUpload, title: "Transferencias de archivos", text: "Envía archivos entre PCs y revisa el historial.", id: "transfers" },
  { to: "/portapapeles", icon: ClipboardList, title: "Portapapeles", text: "Comparte texto, enlaces e imágenes entre dispositivos.", id: "clipboard" },
  { to: "/captura", icon: Camera, title: "Capturar pantalla", text: "Captura, anota y envía una imagen a otro dispositivo.", id: "capture" },
];

export function FilesHub() {
  return (
    <div>
      <PageHeader eyebrow="Archivos" title="Transferencias" />
      <p className="text-slate-400 -mt-4 mb-6">Elige qué quieres hacer con tus archivos y transferencias.</p>
      <div className="grid md:grid-cols-2 gap-4">
        {HUB.map((h) => (
          <Link key={h.to} to={h.to} className="panel panel-hover p-6 flex gap-4 fade-up hover:border-[#C6F432]/50" data-testid={`files-hub-${h.id}`}>
            <h.icon className="h-6 w-6 text-[#C6F432] shrink-0" />
            <span className="flex-1"><span className="block font-display font-bold text-lg">{h.title}</span><span className="block text-sm text-slate-400 mt-1">{h.text}</span></span>
            <ArrowRight className="h-5 w-5 text-slate-500" />
          </Link>
        ))}
      </div>
    </div>
  );
}

export function useDownload() {
  const api = useApi();
  return async (f: any) => {
    const r = await api.get(`/cloud/${f.id}/download`, { responseType: "blob" });
    const url = URL.createObjectURL(r.data);
    const a = document.createElement("a");
    a.href = url;
    a.download = f.name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  };
}

export function PcPathDialog({ title, open, onClose, onSubmit, pathLabel }: any) {
  const { data: devices } = useFetch<any[]>("/devices");
  const [dev, setDev] = useState("");
  const [path, setPath] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="bg-[#0E1117] border-[#222B3D]">
        <DialogHeader><DialogTitle>{title}</DialogTitle></DialogHeader>
        <Select value={dev} onValueChange={setDev}>
          <SelectTrigger data-testid="pc-path-device-select"><SelectValue placeholder="Elige un PC" /></SelectTrigger>
          <SelectContent>{(devices || []).filter((d) => !d.revoked).map((d) => <SelectItem key={d.id} value={d.id} disabled={!d.online}>{d.name}{d.online ? "" : " (apagado)"}</SelectItem>)}</SelectContent>
        </Select>
        <Input value={path} onChange={(e) => setPath(e.target.value)} placeholder={pathLabel} className="font-mono text-xs" data-testid="pc-path-input" />
        <DialogFooter>
          <Button disabled={!dev || !path || busy} className="bg-[#C6F432] text-[#090A0C]" data-testid="pc-path-submit-btn"
            onClick={async () => { setBusy(true); try { await onSubmit(dev, path); onClose(); } finally { setBusy(false); } }}>
            {busy && <Loader2 className="h-4 w-4 mr-2 animate-spin" />}Confirmar
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export default function CloudPage() {
  const api = useApi();
  const download = useDownload();
  const [folder, setFolder] = useState("/");
  const { data, reload } = useFetch<any[]>(`/cloud?folder=${encodeURIComponent(folder)}`, [folder]);
  const [uploading, setUploading] = useState(false);
  const [sendFile, setSendFile] = useState<any>(null);
  const [importOpen, setImportOpen] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const upload = async (files: FileList | null) => {
    if (!files?.length) return;
    setUploading(true);
    try {
      for (const f of Array.from(files)) {
        const fd = new FormData();
        fd.append("file", f);
        fd.append("folder", folder);
        await api.post("/cloud/upload", fd);
      }
      toast.success("Subido a Mi nube");
      reload();
    } catch (e) { toast.error(errMsg(e)); } finally { setUploading(false); }
  };
  const newFolder = async () => {
    const name = window.prompt("Nombre de la carpeta");
    if (name) { await api.post("/cloud/folder", { name, folder }); reload(); }
  };
  const parts = folder.split("/").filter(Boolean);
  return (
    <div>
      <PageHeader eyebrow="Archivos" title="Mi nube">
        <input ref={input} type="file" multiple hidden onChange={(e) => upload(e.target.files)} data-testid="cloud-file-input" />
        <Button onClick={() => input.current?.click()} disabled={uploading} className="bg-[#C6F432] text-[#090A0C]" data-testid="cloud-upload-btn">
          {uploading ? <Loader2 className="h-4 w-4 mr-1 animate-spin" /> : <Upload className="h-4 w-4 mr-1" />}Subir
        </Button>
        <Button variant="outline" onClick={newFolder} data-testid="cloud-new-folder-btn"><FolderPlus className="h-4 w-4 mr-1" />Carpeta</Button>
        <Button variant="outline" onClick={() => setImportOpen(true)} data-testid="cloud-import-pc-btn"><HardDriveDownload className="h-4 w-4 mr-1" />Traer de un PC</Button>
      </PageHeader>
      <div className="flex items-center gap-1 font-mono text-xs mb-4 flex-wrap" data-testid="cloud-breadcrumbs">
        <button onClick={() => setFolder("/")} className="text-[#C6F432]">Mi nube</button>
        {parts.map((p, i) => <span key={i}> / <button onClick={() => setFolder("/" + parts.slice(0, i + 1).join("/"))} className="text-[#C6F432]">{p}</button></span>)}
      </div>
      {data && data.length === 0 && <Empty title="Carpeta vacía">Sube archivos desde este dispositivo o tráelos de un PC.</Empty>}
      <div className="panel divide-y divide-[#1B2232]" data-testid="cloud-list">
        {(data || []).map((f) => (
          <div key={f.id} className="flex items-center gap-3 p-3 group" data-testid={`cloud-item-${f.id}`} data-name={f.name}>
            {f.kind === "folder" ? <Folder className="h-4 w-4 text-[#C6F432]" /> : <Cloud className="h-4 w-4 text-slate-500" />}
            <button className="flex-1 text-left truncate text-sm" onClick={() => (f.kind === "folder" ? setFolder(`${folder === "/" ? "" : folder}/${f.name}`) : download(f))}>{f.name}</button>
            <span className="hidden sm:block font-mono text-[11px] text-slate-500">{fmtSize(f.size)} {fmtDate(f.created_at)}</span>
            {f.kind === "file" && <button aria-label="Descargar" onClick={() => download(f)} data-testid={`cloud-download-${f.name}`}><Download className="h-4 w-4 text-slate-400 hover:text-[#C6F432]" /></button>}
            {f.kind === "file" && <button aria-label="Enviar a un PC" onClick={() => setSendFile(f)} data-testid={`cloud-send-pc-${f.name}`}><Monitor className="h-4 w-4 text-slate-400 hover:text-[#00E5FF]" /></button>}
            <button aria-label="Borrar" onClick={async () => { await api.delete(`/cloud/${f.id}`); reload(); }} data-testid={`cloud-delete-${f.name}`}><Trash2 className="h-4 w-4 text-slate-500 hover:text-[#FF3366]" /></button>
          </div>
        ))}
      </div>
      <PcPathDialog open={!!sendFile} onClose={() => setSendFile(null)} title={`Enviar «${sendFile?.name}» a un PC`} pathLabel="Carpeta de destino, p. ej. C:\Users\yo\Desktop"
        onSubmit={async (d: string, p: string) => { try { const r = await api.post(`/cloud/${sendFile.id}/to-pc`, { device_id: d, path: p }); toast.success(`Enviando a ${r.data.path}`); } catch (e) { toast.error(errMsg(e)); } }} />
      <PcPathDialog open={importOpen} onClose={() => setImportOpen(false)} title="Traer un archivo de un PC" pathLabel="Ruta completa del archivo en el PC"
        onSubmit={async (d: string, p: string) => { try { await api.post("/cloud/from-pc", { device_id: d, path: p }); toast.success("Guardado en Mi nube"); setFolder("/"); reload(); } catch (e) { toast.error(errMsg(e)); } }} />
    </div>
  );
}
