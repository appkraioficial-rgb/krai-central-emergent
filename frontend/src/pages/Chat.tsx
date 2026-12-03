import React, { useEffect, useRef, useState } from "react";
import { Bot, Brain, CheckCircle2, Circle, Loader2, Send, Trash2, XCircle } from "lucide-react";
import { toast } from "sonner";
import { PageHeader } from "@/components/Layout";
import { Shot, VoiceButton } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Input } from "@/components/ui/input";
import { errMsg, useApi, useFetch } from "@/lib/api";
import { useLiveEvent } from "@/lib/live";

function PlanView({ plan }: { plan: any[] }) {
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

function Memory() {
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

export default function Chat() {
  const api = useApi();
  const { data: msgs, setData: setMsgs, reload } = useFetch<any[]>("/chat/messages");
  const [text, setText] = useState("");
  const [live, setLive] = useState<any>(null);
  const bottom = useRef<HTMLDivElement>(null);
  useEffect(() => { bottom.current?.scrollIntoView({ behavior: "smooth" }); }, [msgs, live]);
  useLiveEvent((ev) => {
    if (ev.type !== "chat") return;
    setLive((l: any) => {
      const cur = l && l.task_id === ev.task_id ? l : { task_id: ev.task_id, text: "", plan: [], shots: [], tools: [] };
      if (ev.kind === "delta") return { ...cur, text: cur.text + ev.text };
      if (ev.kind === "plan") return { ...cur, plan: ev.plan };
      if (ev.kind === "shot") return { ...cur, shots: [...cur.shots, ev.shot_id] };
      if (ev.kind === "tool") return { ...cur, tools: [...cur.tools, ev.name] };
      if (ev.kind === "done") { reload(); return null; }
      return cur;
    });
  });
  const send = async () => {
    if (!text.trim()) return;
    const t = text;
    setText("");
    setMsgs((m) => [...(m || []), { id: `tmp-${Date.now()}`, role: "user", content: t }]);
    setLive({ task_id: null, text: "", plan: [], shots: [], tools: [] });
    try {
      const r = await api.post("/chat", { text: t });
      setLive((l: any) => (l && !l.task_id ? { ...l, task_id: r.data.task_id } : l));
    } catch (e) { toast.error(errMsg(e)); setLive(null); }
  };
  return (
    <div>
      <PageHeader eyebrow="Plan por pasos · motor en Motores IA" title="Agente">
        <Button variant="outline" size="sm" onClick={async () => { await api.delete("/chat/messages"); reload(); }} data-testid="chat-clear-btn"><Trash2 className="h-4 w-4 mr-1" />Limpiar</Button>
      </PageHeader>
      <div className="grid lg:grid-cols-12 gap-4">
        <div className="lg:col-span-8 panel flex flex-col h-[calc(100vh-17rem)] lg:h-[calc(100vh-15rem)] min-h-[420px]">
          <div className="flex-1 overflow-auto p-4 sm:p-5 space-y-4" data-testid="chat-messages">
            {(msgs || []).length === 0 && !live && (
              <div className="text-center py-16 text-slate-400 text-sm">
                <Bot className="h-8 w-8 mx-auto mb-3 text-[#C6F432]" />
                Pídele algo: “haz una captura del PC Estudio” o “copia D:\Fotos\hoy al escritorio”.
              </div>
            )}
            {(msgs || []).map((m) => (
              <div key={m.id} className={`flex ${m.role === "user" ? "justify-end" : ""}`}>
                <div className={`max-w-[85%] rounded-xl px-4 py-3 text-sm whitespace-pre-wrap ${m.role === "user" ? "bg-[#C6F432] text-[#090A0C]" : "bg-[#141822] border border-[#222B3D]"}`} data-testid={`chat-msg-${m.role}`}>
                  {m.content}
                  {m.role === "assistant" && <PlanView plan={m.plan} />}
                </div>
              </div>
            ))}
            {live && (
              <div className="max-w-[85%] rounded-xl px-4 py-3 text-sm bg-[#141822] border border-[#00E5FF]/30" data-testid="chat-live-response">
                <div className="flex items-center gap-2 eyebrow text-[#00E5FF] mb-2"><Loader2 className="h-3 w-3 animate-spin" />Trabajando{live.tools.length ? ` · ${live.tools[live.tools.length - 1]}` : ""}</div>
                <div className="whitespace-pre-wrap">{live.text}</div>
                <PlanView plan={live.plan} />
                <div className="flex gap-2 mt-2 flex-wrap">{live.shots.map((s: string) => <Shot key={s} id={s} className="h-24" />)}</div>
              </div>
            )}
            <div ref={bottom} />
          </div>
          <form className="border-t border-[#222B3D] p-3 flex gap-2 items-end" onSubmit={(e) => { e.preventDefault(); send(); }}>
            <Textarea value={text} onChange={(e) => setText(e.target.value)} rows={1} placeholder="Escribe una orden…" className="min-h-10 resize-none"
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }} data-testid="agent-chat-input" />
            <VoiceButton onText={(t) => setText((x) => (x ? x + " " : "") + t)} testid="chat-voice-btn" />
            <Button type="submit" disabled={!text.trim() || (live && !live.task_id)} className="h-10 bg-[#C6F432] text-[#090A0C]" data-testid="agent-chat-send-btn"><Send className="h-4 w-4" /></Button>
          </form>
        </div>
        <div className="lg:col-span-4"><Memory /></div>
      </div>
    </div>
  );
}
