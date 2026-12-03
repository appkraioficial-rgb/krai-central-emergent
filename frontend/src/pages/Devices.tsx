import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Download, KeyRound, Pencil, Trash2, ShieldOff, Terminal } from "lucide-react";
import { toast } from "sonner";
import { PageHeader } from "@/components/Layout";
import { Empty, OnlineDot } from "@/components/common";
import NearbyDevices from "@/components/NearbyDevices";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter,
  AlertDialogHeader, AlertDialogTitle, AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { API, BACKEND_URL, errMsg, fmtDate, useApi, useFetch } from "@/lib/api";
import { useLiveEvent } from "@/lib/live";

function PairingCard({ onPaired }: { onPaired: () => void }) {
  const api = useApi();
  const [code, setCode] = useState<any>(null);
  const [left, setLeft] = useState(0);
  useEffect(() => {
    if (!code) return;
    const t = setInterval(() => setLeft(Math.max(0, Math.round((new Date(code.expires_at).getTime() - Date.now()) / 1000))), 500);
    return () => clearInterval(t);
  }, [code]);
  useLiveEvent((ev) => { if (ev.type === "notice" && ev.item.title === "Nuevo PC vinculado") { setCode(null); onPaired(); } });
  const gen = async () => {
    try { setCode((await api.post("/devices/pairing-code")).data); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div className="panel p-6 border-[#C6F432]/40 shadow-[0_0_20px_rgba(198,244,50,0.08)]" data-testid="pairing-card">
      <p className="eyebrow mb-2">Vincular un PC nuevo</p>
      {code && left > 0 ? (
        <>
          <p className="font-mono text-5xl font-semibold tracking-[0.3em] text-[#C6F432]" data-testid="pairing-code-value">{code.code}</p>
          <p className="font-mono text-xs text-slate-400 mt-2" data-testid="pairing-code-countdown">Caduca en {Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")} · un solo uso</p>
        </>
      ) : (
        <p className="text-sm text-slate-400">Genera un código de un solo uso y escríbelo en el agente de Windows. Cada PC recibe su propia clave.</p>
      )}
      <Button onClick={gen} className="mt-4 bg-[#C6F432] text-[#090A0C] hover:bg-[#B3DE27]" data-testid="generate-pairing-code-btn">
        <KeyRound className="h-4 w-4 mr-2" />{code ? "Generar otro código" : "Generar código"}
      </Button>
    </div>
  );
}

function AgentSetup() {
  return (
    <div className="panel p-6" data-testid="agent-setup-card">
      <p className="eyebrow mb-2">Agente de Windows · KRAI Agent Next</p>
      <ol className="text-sm text-slate-300 space-y-2 list-decimal list-inside">
        <li>Descarga el código del agente y descomprímelo en tu PC.</li>
        <li>Con Python 3.11+ instalado, ejecuta <code className="text-[#C6F432]">build.bat</code>: genera <code>dist\KRAIAgentNext.exe</code>.</li>
        <li>Abre el .exe y pega esta dirección y tu código:</li>
      </ol>
      <div className="terminal mt-3 flex items-center gap-2 break-all" data-testid="agent-server-url"><Terminal className="h-4 w-4 shrink-0 text-[#00E5FF]" />{BACKEND_URL}</div>
      <p className="text-xs text-slate-500 mt-3">Sin firma digital, Windows SmartScreen mostrará un aviso: “Más información” → “Ejecutar de todas formas”. Usa otro nombre de servicio y no choca con agentes anteriores.</p>
      <a href={`${API}/agent/download`} className="mt-4 inline-flex items-center h-10 px-4 rounded-lg border border-[#222B3D] hover:border-[#323F58] text-sm gap-2" data-testid="agent-download-btn">
        <Download className="h-4 w-4" />Descargar agente (.zip)
      </a>
    </div>
  );
}

function DeviceCard({ d, reload }: { d: any; reload: () => void }) {
  const api = useApi();
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(d.name);
  const act = async (fn: () => Promise<any>, ok: string) => {
    try { await fn(); toast.success(ok); reload(); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div className="panel panel-hover p-5 fade-up" data-testid={`device-card-${d.id}`}>
      <div className="flex justify-between items-start gap-3">
        {editing ? (
          <form className="flex gap-2 flex-1" onSubmit={(e) => { e.preventDefault(); setEditing(false); act(() => api.patch(`/devices/${d.id}`, { name }), "Nombre cambiado"); }}>
            <Input value={name} onChange={(e) => setName(e.target.value)} data-testid="device-rename-input" />
            <Button type="submit" size="sm" data-testid="device-rename-save-btn">OK</Button>
          </form>
        ) : (
          <h3 className="font-display font-bold text-lg flex items-center gap-2">{d.name}
            <button onClick={() => setEditing(true)} aria-label="Renombrar" data-testid="device-rename-btn"><Pencil className="h-3.5 w-3.5 text-slate-500" /></button>
          </h3>
        )}
        {d.revoked ? <span className="telemetry text-[#FF3366] border-[#FF3366]/40">Clave anulada</span> : <OnlineDot online={d.online} />}
      </div>
      <dl className="grid grid-cols-2 gap-y-1 mt-4 font-mono text-[11px] text-slate-400">
        <dt>Sistema</dt><dd className="text-slate-200 truncate">{d.os || "—"}</dd>
        <dt>Equipo</dt><dd className="text-slate-200 truncate">{d.hostname || "—"}</dd>
        <dt>CPU / RAM</dt><dd className="text-slate-200">{d.stats?.cpu ?? "—"}% / {d.stats?.ram ?? "—"}%</dd>
        <dt>Plugins</dt><dd className="text-slate-200 truncate">{(d.plugins || []).join(", ") || "—"}</dd>
        <dt>Visto</dt><dd className="text-slate-200">{fmtDate(d.last_seen)}</dd>
      </dl>
      <div className="flex flex-wrap gap-2 mt-5">
        {!d.revoked && <Link to={`/pc/${d.id}`} className="h-9 px-3 rounded-lg bg-[#C6F432] text-[#090A0C] text-sm font-semibold grid place-items-center" data-testid={`device-control-link-${d.id}`}>Controlar</Link>}
        {!d.revoked && d.online && <Link to={`/remoto/${d.id}`} className="h-9 px-3 rounded-lg border border-[#00E5FF]/50 text-[#00E5FF] text-sm grid place-items-center" data-testid={`device-remote-link-${d.id}`}>Remoto en vivo</Link>}
        {!d.revoked && (
          <AlertDialog>
            <AlertDialogTrigger asChild><Button variant="outline" size="sm" className="border-[#FF3366]/40 text-[#FF3366]" data-testid="revoke-pairing-key-btn"><ShieldOff className="h-4 w-4 mr-1" />Anular clave</Button></AlertDialogTrigger>
            <AlertDialogContent className="bg-[#0E1117] border-[#222B3D]">
              <AlertDialogHeader><AlertDialogTitle>¿Anular la clave de {d.name}?</AlertDialogTitle>
                <AlertDialogDescription>El PC se desconecta al instante y no podrá volver a entrar sin un código nuevo.</AlertDialogDescription></AlertDialogHeader>
              <AlertDialogFooter><AlertDialogCancel>Cancelar</AlertDialogCancel>
                <AlertDialogAction className="bg-[#FF3366]" data-testid="revoke-confirm-btn" onClick={() => act(() => api.post(`/devices/${d.id}/revoke`), "Clave anulada")}>Anular</AlertDialogAction></AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        )}
        {d.revoked && <Button variant="outline" size="sm" data-testid="device-delete-btn" onClick={() => act(() => api.delete(`/devices/${d.id}`), "PC eliminado")}><Trash2 className="h-4 w-4 mr-1" />Quitar</Button>}
      </div>
    </div>
  );
}

export default function Devices() {
  const { data, reload } = useFetch<any[]>("/devices");
  useLiveEvent((ev) => { if (ev.type === "device" || ev.type === "stats") reload(); });
  return (
    <div>
      <PageHeader eyebrow="Vinculación segura" title="Dispositivos" />
      <div className="grid lg:grid-cols-2 gap-4 mb-8"><PairingCard onPaired={reload} /><AgentSetup /></div>
      <NearbyDevices devices={data || []} />
      <p className="eyebrow mb-3">Tus PCs ({data?.length ?? 0})</p>
      {data && data.length === 0 && <Empty title="Ningún PC vinculado">Genera un código y escríbelo en KRAI Agent Next. Los móviles no se vinculan: funcionan como mando desde esta web.</Empty>}
      <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-4" data-testid="device-grid">
        {(data || []).map((d) => <DeviceCard key={d.id} d={d} reload={reload} />)}
      </div>
    </div>
  );
}
