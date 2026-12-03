import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { GraduationCap, Plus, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { PageHeader } from "@/components/Layout";
import { Empty } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { errMsg, fmtDate, useApi, useFetch } from "@/lib/api";

export default function Skills() {
  const api = useApi();
  const navigate = useNavigate();
  const { data } = useFetch<any[]>("/skills");
  const [q, setQ] = useState("");
  const create = async () => {
    try {
      const r = await api.post("/skills", { name: "Nueva habilidad", steps: [] });
      navigate(`/habilidades/${r.data.id}`);
    } catch (e) { toast.error(errMsg(e)); }
  };
  const list = (data || []).filter((s) => s.name.toLowerCase().includes(q.toLowerCase()));
  return (
    <div>
      <PageHeader eyebrow="Sirven en todos tus PCs" title="Habilidades">
        <Link to="/ensenar" className="h-10 px-4 rounded-lg bg-[#C6F432] text-[#090A0C] font-semibold text-sm flex items-center gap-2" data-testid="skills-teach-btn"><GraduationCap className="h-4 w-4" />Enseñar</Link>
        <Button variant="outline" onClick={create} data-testid="skills-new-btn"><Plus className="h-4 w-4 mr-1" />Crear a mano</Button>
      </PageHeader>
      <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Buscar habilidad" className="max-w-sm mb-6" data-testid="skills-search-input" />
      {data && list.length === 0 && <Empty title="Sin habilidades">Graba una tarea en “Enseñar” y el agente la convertirá en una habilidad con pasos editables.</Empty>}
      <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-4">
        {list.map((s) => (
          <Link key={s.id} to={`/habilidades/${s.id}`} className="panel panel-hover p-5 fade-up block" data-testid={`skill-card-${s.id}`}>
            <div className="flex justify-between items-start gap-2">
              <h3 className="font-display font-bold text-lg flex items-center gap-2"><Sparkles className="h-4 w-4 text-[#C6F432]" />{s.name}</h3>
              <span className="telemetry text-[#00E5FF] border-[#00E5FF]/40">v{s.version}</span>
            </div>
            <p className="text-sm text-slate-400 mt-2 line-clamp-2">{s.description || "Sin descripción"}</p>
            <div className="flex flex-wrap gap-1.5 mt-4">
              <span className="telemetry text-slate-300 border-slate-700">{s.steps?.length || 0} pasos</span>
              {(s.variables || []).slice(0, 3).map((v: any) => <span key={v.key} className="telemetry text-[#C6F432] border-[#C6F432]/30">{`{{${v.key}}}`}</span>)}
              {(s.requires || []).map((r: string) => <span key={r} className="telemetry text-[#FFB800] border-[#FFB800]/30">{r}</span>)}
            </div>
            <p className="font-mono text-[10px] text-slate-500 mt-4">Editada {fmtDate(s.updated_at)}</p>
          </Link>
        ))}
      </div>
    </div>
  );
}
