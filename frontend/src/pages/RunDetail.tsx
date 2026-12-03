import React, { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Play, Square } from "lucide-react";
import { toast } from "sonner";
import { PageHeader } from "@/components/Layout";
import { Shot, StatusBadge } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { errMsg, fmtDate, useApi, useFetch } from "@/lib/api";
import { useLiveEvent } from "@/lib/live";

const LOG_COLOR: Record<string, string> = { ok: "text-[#C6F432]", running: "text-[#00E5FF]", warning: "text-[#FFB800]", info: "text-slate-300", failed: "text-[#FF3366]" };

export default function RunDetail() {
  const { id } = useParams();
  const api = useApi();
  const { data: run, setData, reload } = useFetch<any>(`/runs/${id}`);
  const [corr, setCorr] = useState("");
  useLiveEvent((ev) => {
    if (ev.type === "run" && ev.item.id === id) reload();
    if (ev.type === "run_log" && ev.run_id === id) setData((r: any) => (r ? { ...r, log: [...(r.log || []), ev.entry] } : r));
  });
  if (!run) return null;
  const active = ["running", "paused", "needs_help"].includes(run.status);
  const resume = async () => {
    try { await api.post(`/runs/${id}/resume`, { correction: corr || null }); setCorr(""); reload(); } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div>
      <PageHeader eyebrow={`Ejecución · ${run.trigger === "schedule" ? "programada" : run.trigger}`} title={run.skill_name}>
        <StatusBadge status={run.status} testid="run-status-badge" />
        {active && <Button variant="outline" className="border-[#FF3366]/50 text-[#FF3366]" onClick={() => api.post(`/runs/${id}/cancel`)} data-testid="run-cancel-btn"><Square className="h-4 w-4 mr-1" />Detener</Button>}
      </PageHeader>
      <div className="grid lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 space-y-4">
          {["paused", "needs_help"].includes(run.status) && (
            <div className="panel p-5 border-[#FFB800]/50" data-testid="run-help-panel">
              <p className="font-semibold text-[#FFB800]">{run.status === "paused" ? "En pausa" : "El agente necesita ayuda"}</p>
              <p className="text-sm text-slate-300 mt-1">{run.pause_reason}</p>
              {run.status === "needs_help" && <Textarea value={corr} onChange={(e) => setCorr(e.target.value)} className="mt-3" placeholder="Opcional: explícale qué debe hacer. Se guarda como corrección." data-testid="run-correction-input" />}
              <Button onClick={resume} className="mt-3 bg-[#C6F432] text-[#090A0C]" data-testid="run-resume-btn"><Play className="h-4 w-4 mr-1" />Continuar</Button>
            </div>
          )}
          {run.error && <div className="panel p-4 border-[#FF3366]/40 text-sm text-[#FF3366]" data-testid="run-error">{run.error}</div>}
          <div className="terminal max-h-[60vh] overflow-auto space-y-2" data-testid="run-log">
            {(run.log || []).map((l: any, i: number) => (
              <div key={i}>
                <span className="text-slate-500">{new Date(l.at).toLocaleTimeString("es-ES")}</span> <span className={LOG_COLOR[l.status] || ""}>{l.msg}</span>
                {l.shot_id && <div className="mt-1"><Shot id={l.shot_id} className="h-28" /></div>}
              </div>
            ))}
          </div>
        </div>
        <div className="space-y-4">
          <div className="panel p-5 font-mono text-xs space-y-1.5">
            <p><span className="text-slate-500">PC:</span> {run.device_name || run.device_id}</p>
            <p><span className="text-slate-500">Versión:</span> v{run.skill_version}</p>
            <p><span className="text-slate-500">Paso:</span> {run.current_step || 0}/{run.total_steps || 0}</p>
            <p><span className="text-slate-500">Inicio:</span> {fmtDate(run.started_at)}</p>
            <p><span className="text-slate-500">Fin:</span> {fmtDate(run.finished_at)}</p>
            {Object.entries(run.variables || {}).map(([k, v]) => <p key={k}><span className="text-[#C6F432]">{`{{${k}}}`}</span> {String(v)}</p>)}
            <Link to={`/habilidades/${run.skill_id}`} className="block text-[#C6F432] pt-2">Abrir habilidad →</Link>
          </div>
          {(run.shots || []).map((s: string) => <Shot key={s} id={s} className="w-full" testid="run-final-shot" />)}
        </div>
      </div>
    </div>
  );
}
