import React from "react";
import { Link } from "react-router-dom";
import { CalendarClock, GraduationCap, MonitorSmartphone, ShieldAlert, Sparkles } from "lucide-react";
import { PageHeader } from "@/components/Layout";
import { OnlineDot, StatusBadge } from "@/components/common";
import { fmtDate, useFetch } from "@/lib/api";
import { useLiveEvent } from "@/lib/live";

function Stat({ label, value, icon: Icon, testid, accent = "text-[#C6F432]" }: any) {
  return (
    <div className="panel p-5 fade-up" data-testid={testid}>
      <div className="flex items-center justify-between"><p className="eyebrow">{label}</p><Icon className={`h-4 w-4 ${accent}`} /></div>
      <p className="mt-4 font-display font-black text-4xl">{value}</p>
    </div>
  );
}

export default function Dashboard() {
  const { data, reload } = useFetch<any>("/dashboard");
  useLiveEvent((ev) => { if (["device", "run", "confirmation", "notice"].includes(ev.type)) reload(); });
  const devices = data?.devices || [];
  const online = devices.filter((d: any) => d.online).length;
  return (
    <div>
      <PageHeader eyebrow="Agente único · tu cuenta" title="Centro de mando">
        <Link to="/ensenar" className="h-10 px-4 rounded-lg bg-[#C6F432] text-[#090A0C] font-semibold text-sm flex items-center gap-2 hover:bg-[#B3DE27]" data-testid="quick-teach-btn">
          <GraduationCap className="h-4 w-4" />Enseñar habilidad
        </Link>
        <Link to="/dispositivos" className="h-10 px-4 rounded-lg border border-[#222B3D] text-sm flex items-center gap-2 hover:border-[#323F58]" data-testid="quick-pair-btn">
          <MonitorSmartphone className="h-4 w-4" />Vincular PC
        </Link>
      </PageHeader>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <Stat label="PCs en línea" value={`${online}/${devices.length}`} icon={MonitorSmartphone} testid="stat-online-devices" />
        <Stat label="Habilidades" value={data?.skills ?? "—"} icon={Sparkles} testid="stat-skills" accent="text-[#00E5FF]" />
        <Stat label="Tareas activas" value={data?.schedules?.length ?? "—"} icon={CalendarClock} testid="stat-schedules" accent="text-[#00E5FF]" />
        <Stat label="Por confirmar" value={data?.pending_confirmations ?? 0} icon={ShieldAlert} testid="stat-confirmations" accent="text-[#FFB800]" />
      </div>

      <div className="grid lg:grid-cols-3 gap-4 mt-4">
        <section className="panel p-5 lg:col-span-2">
          <div className="flex justify-between items-center mb-4"><h3 className="font-display font-bold">Tus PCs</h3><Link to="/dispositivos" className="text-xs text-[#C6F432]">Gestionar</Link></div>
          {devices.length === 0 && <p className="text-sm text-slate-400">Aún no hay PCs. Genera un código en Dispositivos e instala el agente.</p>}
          <div className="grid sm:grid-cols-2 gap-3">
            {devices.map((d: any) => (
              <Link key={d.id} to={`/pc/${d.id}`} className="panel panel-hover p-4 bg-[#141822]" data-testid={`dash-device-${d.id}`}>
                <div className="flex justify-between"><span className="font-semibold">{d.name}</span><OnlineDot online={d.online} /></div>
                <p className="font-mono text-[11px] text-slate-500 mt-2">{d.os} · CPU {d.stats?.cpu ?? "—"}% · RAM {d.stats?.ram ?? "—"}%</p>
              </Link>
            ))}
          </div>
        </section>
        <section className="panel p-5">
          <h3 className="font-display font-bold mb-4">Próximas ejecuciones</h3>
          {(data?.schedules || []).length === 0 && <p className="text-sm text-slate-400">Nada programado.</p>}
          <ul className="space-y-3">
            {(data?.schedules || []).map((s: any) => (
              <li key={s.id} className="flex justify-between gap-2 text-sm"><span className="truncate">{s.name || s.label}</span><span className="font-mono text-xs text-[#00E5FF] shrink-0">{fmtDate(s.next_run)}</span></li>
            ))}
          </ul>
        </section>
        <section className="panel p-5 lg:col-span-2">
          <h3 className="font-display font-bold mb-4">Últimas ejecuciones</h3>
          {(data?.runs || []).length === 0 && <p className="text-sm text-slate-400">Todavía no se ha ejecutado ninguna habilidad.</p>}
          <div className="divide-y divide-[#1B2232]">
            {(data?.runs || []).map((r: any) => (
              <Link key={r.id} to={`/ejecuciones/${r.id}`} className="flex items-center justify-between py-3 gap-3 hover:bg-[#141822] px-2 rounded" data-testid={`dash-run-${r.id}`}>
                <span className="min-w-0"><span className="block truncate text-sm">{r.skill_name}</span><span className="font-mono text-[11px] text-slate-500">{r.device_name || ""} · {fmtDate(r.started_at)}</span></span>
                <StatusBadge status={r.status} />
              </Link>
            ))}
          </div>
        </section>
        <section className="panel p-5">
          <h3 className="font-display font-bold mb-4">Avisos recientes</h3>
          <ul className="space-y-3">
            {(data?.notices || []).map((n: any) => (
              <li key={n.id} className="text-sm"><span className="block">{n.title}</span><span className="text-xs text-slate-500">{n.body}</span></li>
            ))}
          </ul>
        </section>
      </div>
    </div>
  );
}
