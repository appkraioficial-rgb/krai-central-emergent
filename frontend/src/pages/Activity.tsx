import React, { useState } from "react";
import { ShieldCheck } from "lucide-react";
import { PageHeader } from "@/components/Layout";
import { Input } from "@/components/ui/input";
import { fmtDate, useFetch } from "@/lib/api";
import { useLive, useLiveEvent } from "@/lib/live";

const ST: Record<string, string> = { ok: "text-[#C6F432]", failed: "text-[#FF3366]", waiting: "text-[#FFB800]" };

export default function Activity() {
  const { data, setData } = useFetch<any[]>("/activity");
  const { data: devices } = useFetch<any[]>("/devices");
  const { confirmations, stopped } = useLive();
  const [q, setQ] = useState("");
  useLiveEvent((ev) => { if (ev.type === "activity") setData((d) => [ev.item, ...(d || [])]); });
  const names = Object.fromEntries((devices || []).map((d) => [d.id, d.name]));
  const list = (data || []).filter((a) => `${a.title} ${a.detail}`.toLowerCase().includes(q.toLowerCase()));
  return (
    <div>
      <PageHeader eyebrow="Seguridad" title="Registro completo" />
      <div className="grid md:grid-cols-3 gap-4 mb-6">
        <div className="panel p-5"><p className="eyebrow">Estado</p><p className={`font-display font-black text-2xl mt-2 ${stopped ? "text-[#FF3366]" : "text-[#C6F432]"}`} data-testid="security-state">{stopped ? "DETENIDO" : "OPERATIVO"}</p></div>
        <div className="panel p-5"><p className="eyebrow">Confirmaciones pendientes</p><p className="font-display font-black text-2xl mt-2 text-[#FFB800]" data-testid="security-pending-count">{confirmations.length}</p></div>
        <div className="panel p-5 text-sm text-slate-400 flex gap-3"><ShieldCheck className="h-5 w-5 text-[#C6F432] shrink-0" />Siempre pide confirmación antes de borrar, instalar, ejecutar comandos o enviar cosas fuera.</div>
      </div>
      <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Filtrar registro" className="max-w-sm mb-4" data-testid="activity-filter-input" />
      <div className="panel overflow-x-auto">
        <table className="w-full text-sm" data-testid="activity-table">
          <thead><tr className="eyebrow text-left border-b border-[#222B3D]"><th className="p-3">Hora</th><th className="p-3">Acción</th><th className="p-3">PC</th><th className="p-3">Detalle</th><th className="p-3">Estado</th></tr></thead>
          <tbody>
            {list.map((a) => (
              <tr key={a.id} className="border-b border-[#1B2232] hover:bg-[#141822]">
                <td className="p-3 font-mono text-[11px] text-slate-500 whitespace-nowrap">{fmtDate(a.at)}</td>
                <td className="p-3 font-mono text-xs">{a.title}</td>
                <td className="p-3 text-xs text-slate-400">{names[a.device_id] || "—"}</td>
                <td className="p-3 text-xs text-slate-400 max-w-md truncate">{a.detail}{a.extra?.error ? ` · ${a.extra.error}` : ""}</td>
                <td className={`p-3 font-mono text-[11px] uppercase ${ST[a.status] || ""}`}>{a.status}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
