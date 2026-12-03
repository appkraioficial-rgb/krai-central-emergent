import React, { useState } from "react";
import { Cpu, HelpCircle, Loader2, Printer, Radar, Smartphone, Speaker, Tv, Wifi } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { BACKEND_URL, errMsg, fmtDate, useApi, useFetch } from "@/lib/api";

const KIND: Record<string, { icon: any; label: string }> = {
  pc: { icon: Cpu, label: "PC" }, movil: { icon: Smartphone, label: "Móvil" }, alexa: { icon: Speaker, label: "Alexa / Echo" },
  tv: { icon: Tv, label: "TV / Chromecast" }, impresora: { icon: Printer, label: "Impresora" }, iot: { icon: Wifi, label: "Dispositivo inteligente" },
  desconocido: { icon: HelpCircle, label: "Desconocido" },
};

function Row({ d, scanner }: { d: any; scanner: string }) {
  const api = useApi();
  const [busy, setBusy] = useState(false);
  const k = KIND[d.kind] || KIND.desconocido;
  const invite = async () => {
    setBusy(true);
    try {
      await api.post(`/devices/${scanner}/invite`, { ip: d.ip, server: BACKEND_URL });
      toast.success("Invitación enviada: acéptala en ese PC escribiendo «s»");
    } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  return (
    <div className="flex items-center gap-3 py-3 px-2" data-testid={`nearby-device-${d.ip}`}>
      <k.icon className={`h-5 w-5 shrink-0 ${d.krai ? "text-[#C6F432]" : d.kind === "alexa" ? "text-[#00E5FF]" : "text-slate-400"}`} />
      <div className="flex-1 min-w-0">
        <p className="text-sm truncate">{d.krai?.name || d.hostname || d.vendor || k.label}{d.is_self && <span className="text-slate-500"> (este PC)</span>}</p>
        <p className="font-mono text-[10px] text-slate-500 truncate">{d.ip} {d.mac && `· ${d.mac}`} {d.vendor && `· ${d.vendor}`} · {k.label}{d.ports?.length ? ` · ${d.ports.map((p: any) => p.service).filter((v: string, i: number, a: string[]) => a.indexOf(v) === i).join(", ")}` : ""}</p>
      </div>
      {d.krai && d.krai.paired && <span className="telemetry text-[#C6F432] border-[#C6F432]/40">KRAI</span>}
      {d.krai && !d.krai.paired && (
        <Button size="sm" onClick={invite} disabled={busy} className="bg-[#C6F432] text-[#090A0C]" data-testid={`nearby-pair-btn-${d.ip}`}>
          {busy && <Loader2 className="h-4 w-4 mr-1 animate-spin" />}Vincular
        </Button>
      )}
      {d.kind === "alexa" && <a href="/alexa" className="text-xs text-[#00E5FF] shrink-0" data-testid={`nearby-alexa-link-${d.ip}`}>Conectar con Alexa</a>}
    </div>
  );
}

export default function NearbyDevices({ devices }: { devices: any[] }) {
  const api = useApi();
  const { data: scans, setData } = useFetch<any[]>("/network");
  const [scanner, setScanner] = useState("");
  const [busy, setBusy] = useState(false);
  const online = devices.filter((d) => d.online && !d.revoked);
  const current = scans?.find((s) => s.device_id === scanner) || scans?.[0];
  const scan = async () => {
    setBusy(true);
    try {
      const r = await api.post(`/devices/${scanner}/scan`);
      setData((s) => [r.data, ...(s || []).filter((x) => x.device_id !== scanner)]);
      toast.success(`${r.data.devices.length} dispositivos encontrados`);
    } catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  return (
    <div className="panel p-6 mb-8" data-testid="nearby-devices-card">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-3 mb-4">
        <div>
          <p className="eyebrow mb-1 flex items-center gap-2"><Radar className="h-3.5 w-3.5" />Dispositivos cercanos</p>
          <p className="text-xs text-slate-500 max-w-xl">Un PC vinculado busca todo lo que hay en su red wifi. Los PCs con KRAI Agent Next sin vincular se pueden vincular con un toque (hay que aceptar en ese PC). El resto solo se muestra.</p>
        </div>
        <div className="flex gap-2">
          <Select value={scanner} onValueChange={setScanner}>
            <SelectTrigger className="w-48" data-testid="nearby-scanner-select"><SelectValue placeholder="Buscar desde…" /></SelectTrigger>
            <SelectContent>{online.map((d) => <SelectItem key={d.id} value={d.id}>{d.name}</SelectItem>)}</SelectContent>
          </Select>
          <Button onClick={scan} disabled={!scanner || busy} className="bg-[#C6F432] text-[#090A0C]" data-testid="nearby-scan-btn">
            {busy ? <Loader2 className="h-4 w-4 mr-1 animate-spin" /> : <Radar className="h-4 w-4 mr-1" />}Buscar
          </Button>
        </div>
      </div>
      {busy && <p className="font-mono text-xs text-[#00E5FF] mb-2">Buscando en la red… puede tardar hasta un minuto.</p>}
      {current ? (
        <>
          <p className="font-mono text-[11px] text-slate-500 mb-2" data-testid="nearby-scan-meta">Red {current.network} · desde {current.device_name} · {fmtDate(current.at)} · {current.devices.length} dispositivos</p>
          <div className="divide-y divide-[#1B2232] max-h-[420px] overflow-auto" data-testid="nearby-list">
            {current.devices.map((d: any) => <Row key={d.ip} d={d} scanner={current.device_id} />)}
          </div>
        </>
      ) : <p className="text-sm text-slate-500">Elige un PC encendido y pulsa Buscar.</p>}
    </div>
  );
}
