import React, { useState } from "react";
import { Send } from "lucide-react";
import { toast } from "sonner";
import { PageHeader } from "@/components/Layout";
import { TransfersTab } from "@/pages/DeviceControl";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { errMsg, useApi, useFetch } from "@/lib/api";

function DevSelect({ value, onChange, devices, testid, placeholder }: any) {
  return (
    <Select value={value} onValueChange={onChange}>
      <SelectTrigger data-testid={testid}><SelectValue placeholder={placeholder} /></SelectTrigger>
      <SelectContent>{devices.map((d: any) => <SelectItem key={d.id} value={d.id}>{d.name}</SelectItem>)}</SelectContent>
    </Select>
  );
}

export default function Transfers() {
  const api = useApi();
  const { data: devices } = useFetch<any[]>("/devices");
  const [f, setF] = useState({ src_device: "", src_path: "", dst_device: "", dst_path: "" });
  const online = (devices || []).filter((d) => d.online);
  const send = async () => {
    try { await api.post("/transfers", f); toast.success("Transferencia iniciada"); setF({ ...f, src_path: "" }); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div>
      <PageHeader eyebrow="Archivos" title="Transferencias de archivos" />
      <div className="panel p-5 grid md:grid-cols-2 gap-3 mb-6" data-testid="transfer-form">
        <DevSelect value={f.src_device} onChange={(v: string) => setF({ ...f, src_device: v })} devices={online} testid="transfer-src-device-select" placeholder="PC de origen" />
        <DevSelect value={f.dst_device} onChange={(v: string) => setF({ ...f, dst_device: v })} devices={online} testid="transfer-dst-device-select" placeholder="PC de destino" />
        <Input value={f.src_path} onChange={(e) => setF({ ...f, src_path: e.target.value })} placeholder="Ruta del archivo en el origen" className="font-mono text-xs" data-testid="transfer-src-path-input" />
        <Input value={f.dst_path} onChange={(e) => setF({ ...f, dst_path: e.target.value })} placeholder="Ruta completa en el destino (con nombre)" className="font-mono text-xs" data-testid="transfer-dst-path-input" />
        <Button onClick={send} disabled={!f.src_device || !f.dst_device || !f.src_path || !f.dst_path} className="bg-[#C6F432] text-[#090A0C] md:col-span-2" data-testid="transfer-send-btn"><Send className="h-4 w-4 mr-1" />Enviar por partes</Button>
      </div>
      <p className="eyebrow mb-3">Historial</p>
      <TransfersTab />
    </div>
  );
}
