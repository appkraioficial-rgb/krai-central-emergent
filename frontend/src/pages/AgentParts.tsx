import React, { useState } from "react";
import { Brain, CheckCircle2, Circle, Loader2, Trash2, XCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useApi, useFetch } from "@/lib/api";

export function PlanView({ plan }: { plan: any[] }) {
  if (!plan?.length) return null;
  const done = plan.filter((p) => p.status === "done").length;
  return (
    <div className="mt-3 bg-[#07080A] border border-[#1B2232] rounded-lg p-3" data-testid="agent-plan">
      <div className="flex justify-between eyebrow mb-2"><span>Plan</span><span className="text-[#00E5FF]">{done}/{plan.length}</span></div>
      <div className="h-1 bg-[#141822] rounded mb-3 overflow-hidden"><div className="h-full bg-[#C6F432] transition-[width] duration-500" style={{ width: `${(100 * done) / plan.length}%` }} /></div>
      <ol className="space-y-2">
        {plan.map((s, i) => (
          <li key={i} className="flex gap-2 text-sm" data-testid="agent-plan-step-item">
            {s.status === "done" ? <CheckCircle2 className="h-4 w-4 text-[#C6F432] shrink-0 mt-0.5" /> : s.status === "running" ? <Loader2 className="h-4 w-4 text-[#00E5FF] animate-spin shrink-0 mt-0.5" /> : s.status === "failed" ? <XCircle className="h-4 w-4 text-[#FF3366] shrink-0 mt-0.5" /> : <Circle className="h-4 w-4 text-slate-600 shrink-0 mt-0.5" />}
            <span className={s.status === "pending" ? "text-slate-400" : ""}>{s.title}{s.note && <span className="block text-xs text-slate-500">{s.note}</span>}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}

export function Memory() {
  const api = useApi();
  const { data, reload } = useFetch<any[]>("/memory");
  const [fact, setFact] = useState("");
  return (
    <div className="panel p-5" data-testid="memory-panel">
      <p className="eyebrow mb-1 flex items-center gap-2"><Brain className="h-3.5 w-3.5" />Memoria del agente</p>
      <p className="text-xs text-slate-500 mb-3">La misma en todos tus PCs y móviles.</p>
      <form className="flex gap-2 mb-3" onSubmit={async (e) => { e.preventDefault(); if (!fact.trim()) return; await api.post("/memory", { fact }); setFact(""); reload(); }}>
        <Input value={fact} onChange={(e) => setFact(e.target.value)} placeholder="Ej.: mis RAW están en D:\Fotos" data-testid="memory-input" />
        <Button type="submit" size="sm" data-testid="memory-add-btn">Guardar</Button>
      </form>
      <ul className="space-y-2 max-h-72 overflow-auto">
        {(data || []).map((m) => (
          <li key={m.id} className="flex gap-2 text-sm bg-[#141822] rounded p-2">
            <span className="flex-1">{m.fact}</span>
            <button aria-label="Olvidar" data-testid={`memory-delete-${m.id}`} onClick={async () => { await api.delete(`/memory/${m.id}`); reload(); }}><Trash2 className="h-3.5 w-3.5 text-slate-500" /></button>
          </li>
        ))}
      </ul>
    </div>
  );
}
