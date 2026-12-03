import React, { useState } from "react";
import { Link } from "react-router-dom";
import { CalendarPlus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { PageHeader } from "@/components/Layout";
import { Empty, Shot, StatusBadge } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { errMsg, fmtDate, useApi, useFetch } from "@/lib/api";
import { useLiveEvent } from "@/lib/live";

const DAYS = ["L", "M", "X", "J", "V", "S", "D"];
const TZ = Intl.DateTimeFormat().resolvedOptions().timeZone || "Europe/Madrid";

function NewSchedule({ open, onClose, done }: any) {
  const api = useApi();
  const { data: skills } = useFetch<any[]>("/skills");
  const { data: devices } = useFetch<any[]>("/devices");
  const [f, setF] = useState<any>({ name: "", skill_id: "", device_id: "", kind: "weekly", days: [0], time: "09:00", date: "", tz: TZ });
  const set = (k: string, v: any) => setF({ ...f, [k]: v });
  const save = async () => {
    try { await api.post("/schedules", { ...f, date: f.date || null, name: f.name || skills?.find((s) => s.id === f.skill_id)?.name }); toast.success("Tarea programada"); done(); onClose(); }
    catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="bg-[#0E1117] border-[#222B3D]">
        <DialogHeader><DialogTitle>Nueva tarea programada</DialogTitle></DialogHeader>
        <Input value={f.name} onChange={(e) => set("name", e.target.value)} placeholder="Nombre (opcional)" data-testid="schedule-name-input" />
        <Select value={f.skill_id} onValueChange={(v) => set("skill_id", v)}>
          <SelectTrigger data-testid="schedule-skill-select"><SelectValue placeholder="Habilidad" /></SelectTrigger>
          <SelectContent>{(skills || []).map((s) => <SelectItem key={s.id} value={s.id}>{s.name}</SelectItem>)}</SelectContent>
        </Select>
        <Select value={f.device_id} onValueChange={(v) => set("device_id", v)}>
          <SelectTrigger data-testid="schedule-device-select"><SelectValue placeholder="PC" /></SelectTrigger>
          <SelectContent>{(devices || []).filter((d) => !d.revoked).map((d) => <SelectItem key={d.id} value={d.id}>{d.name}</SelectItem>)}</SelectContent>
        </Select>
        <Select value={f.kind} onValueChange={(v) => set("kind", v)}>
          <SelectTrigger data-testid="schedule-kind-select"><SelectValue /></SelectTrigger>
          <SelectContent><SelectItem value="weekly">Días de la semana</SelectItem><SelectItem value="daily">Cada día</SelectItem><SelectItem value="once">Una vez</SelectItem></SelectContent>
        </Select>
        {f.kind === "weekly" && (
          <div className="flex gap-1.5">
            {DAYS.map((d, i) => (
              <button key={i} type="button" data-testid={`schedule-day-${i}`} onClick={() => set("days", f.days.includes(i) ? f.days.filter((x: number) => x !== i) : [...f.days, i])}
                className={`h-9 w-9 rounded-lg font-mono text-sm border ${f.days.includes(i) ? "bg-[#C6F432] text-[#090A0C] border-[#C6F432]" : "border-[#222B3D] text-slate-400"}`}>{d}</button>
            ))}
          </div>
        )}
        <div className="flex gap-2">
          {f.kind === "once" && <Input type="date" value={f.date} onChange={(e) => set("date", e.target.value)} data-testid="schedule-date-input" />}
          <Input type="time" value={f.time} onChange={(e) => set("time", e.target.value)} className="w-32" data-testid="schedule-time-input" />
          <Input value={f.tz} onChange={(e) => set("tz", e.target.value)} className="font-mono text-xs" data-testid="schedule-tz-input" />
        </div>
        <p className="text-xs text-slate-500">Si el PC está apagado a esa hora, la tarea se da por perdida y te avisa. No se ejecuta más tarde.</p>
        <DialogFooter><Button onClick={save} disabled={!f.skill_id || !f.device_id} className="bg-[#C6F432] text-[#090A0C]" data-testid="schedule-save-btn">Programar</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export default function Schedules() {
  const api = useApi();
  const { data, reload } = useFetch<any[]>("/schedules");
  const { data: runs, reload: reloadRuns } = useFetch<any[]>("/runs");
  const [open, setOpen] = useState(false);
  useLiveEvent((ev) => { if (ev.type === "run") { reloadRuns(); reload(); } });
  const toggle = async (s: any) => {
    try { await api.put(`/schedules/${s.id}`, { ...s, enabled: !s.enabled }); reload(); } catch (e) { toast.error(errMsg(e)); }
  };
  const scheduled = (runs || []).filter((r) => r.trigger === "schedule");
  return (
    <div>
      <PageHeader eyebrow="Programador" title="Tareas programadas">
        <Button onClick={() => setOpen(true)} className="bg-[#C6F432] text-[#090A0C]" data-testid="schedule-new-btn"><CalendarPlus className="h-4 w-4 mr-1" />Programar</Button>
      </PageHeader>
      {data && data.length === 0 && <Empty title="Nada programado">Por ejemplo: “cada lunes a las 9” ejecutar tu habilidad en el PC del estudio.</Empty>}
      <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-4">
        {(data || []).map((s) => (
          <div key={s.id} className="panel p-5" data-testid={`schedule-card-${s.id}`}>
            <div className="flex justify-between items-start gap-2">
              <h3 className="font-display font-bold">{s.name}</h3>
              <Switch checked={s.enabled} onCheckedChange={() => toggle(s)} data-testid={`schedule-toggle-${s.id}`} />
            </div>
            <p className="text-sm text-[#C6F432] mt-2">{s.label}</p>
            <p className="font-mono text-[11px] text-slate-500 mt-1">{s.tz} · próxima: <span className="text-[#00E5FF]">{s.enabled ? fmtDate(s.next_run) : "pausada"}</span></p>
            <div className="flex justify-end mt-3">
              <button aria-label="Borrar" data-testid={`schedule-delete-${s.id}`} onClick={async () => { await api.delete(`/schedules/${s.id}`); reload(); }}><Trash2 className="h-4 w-4 text-slate-500 hover:text-[#FF3366]" /></button>
            </div>
          </div>
        ))}
      </div>
      <h2 className="font-display font-extrabold text-2xl mt-10 mb-4">Historial</h2>
      <div className="panel divide-y divide-[#1B2232]" data-testid="schedule-history">
        {scheduled.length === 0 && <p className="p-4 text-sm text-slate-500">Sin ejecuciones programadas todavía.</p>}
        {scheduled.map((r) => (
          <Link key={r.id} to={`/ejecuciones/${r.id}`} className="flex items-center gap-4 p-4 hover:bg-[#141822]">
            {r.shots?.[0] ? <Shot id={r.shots[r.shots.length - 1]} className="h-12 w-20" /> : <div className="h-12 w-20 rounded-lg bg-[#07080A]" />}
            <span className="flex-1 min-w-0"><span className="block truncate text-sm">{r.skill_name}</span><span className="font-mono text-[11px] text-slate-500">{fmtDate(r.started_at)} {r.error ? `· ${r.error}` : ""}</span></span>
            <StatusBadge status={r.status} />
          </Link>
        ))}
      </div>
      <NewSchedule open={open} onClose={() => setOpen(false)} done={reload} />
    </div>
  );
}
