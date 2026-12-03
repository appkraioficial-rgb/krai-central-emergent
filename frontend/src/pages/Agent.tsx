import React, { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Archive, ArchiveRestore, AudioLines, Bot, FolderOpen, Loader2, MessageSquarePlus, Paperclip, Send, Trash2, Volume2, VolumeX, X } from "lucide-react";
import { toast } from "sonner";
import { Shot, VoiceButton } from "@/components/common";
import ProjectsSheet from "@/components/agent/ProjectsSheet";
import VoiceMode, { speak } from "@/components/agent/VoiceMode";
import { WAKE_KEY, WAKE_PHRASE_KEY, wakeSupported } from "@/components/WakeWord";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { errMsg, fmtSize, useApi, useFetch } from "@/lib/api";
import { useLiveEvent } from "@/lib/live";
import { Memory, PlanView } from "./AgentParts";

function WakeSettings() {
  const api = useApi();
  const [on, setOn] = useState(localStorage.getItem(WAKE_KEY) === "1");
  const [phrase, setPhrase] = useState(localStorage.getItem(WAKE_PHRASE_KEY) || "hola krai");
  const apply = async (enabled: boolean, p = phrase) => {
    try {
      const r = await api.put("/voice-settings", { wake_phrase: p, speak_replies: true });
      localStorage.setItem(WAKE_PHRASE_KEY, r.data.wake_phrase);
      localStorage.setItem(WAKE_KEY, enabled ? "1" : "0");
      setOn(enabled);
      window.dispatchEvent(new Event("krai-wake-config"));
      if (enabled) toast.success(`Di «${r.data.wake_phrase}» para hablar con KRAI`);
    } catch (e) { toast.error(errMsg(e)); }
  };
  useEffect(() => { api.get("/voice-settings").then((r) => { setPhrase(r.data.wake_phrase); localStorage.setItem(WAKE_PHRASE_KEY, r.data.wake_phrase); }).catch(() => {}); }, [api]);
  return (
    <div className="panel p-5 mb-4" data-testid="wake-settings">
      <div className="flex items-center justify-between gap-2">
        <p className="eyebrow">Activación por voz</p>
        <Switch checked={on} disabled={!wakeSupported()} onCheckedChange={(v) => apply(v)} data-testid="wake-toggle" />
      </div>
      <form className="flex gap-2 mt-3" onSubmit={(e) => { e.preventDefault(); apply(on); }}>
        <Input value={phrase} onChange={(e) => setPhrase(e.target.value)} placeholder="hola krai" data-testid="wake-phrase-input" />
        <Button type="submit" variant="outline" size="sm" data-testid="wake-phrase-save-btn">Guardar</Button>
      </form>
      <p className="text-xs text-slate-500 mt-2">{wakeSupported() ? "Funciona mientras la app está abierta y con permiso de micrófono. Al oír la frase empieza una conversación por voz." : "Este navegador no permite escuchar la frase. Usa Chrome en PC o Android."}</p>
    </div>
  );
}

export default function Agent() {
  const api = useApi();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const { data: threads, reload: reloadThreads } = useFetch<any[]>("/threads");
  const { data: projects, reload: reloadProjects } = useFetch<any[]>("/projects");
  const [threadId, setThreadId] = useState<string | null>(null);
  const [msgs, setMsgs] = useState<any[]>([]);
  const [text, setText] = useState("");
  const [files, setFiles] = useState<any[]>([]);
  const [uploading, setUploading] = useState(false);
  const [live, setLive] = useState<any>(null);
  const [sheet, setSheet] = useState(false);
  const [voice, setVoice] = useState(false);
  const [speakOn, setSpeakOn] = useState(localStorage.getItem("krai-speak") === "1");
  const waiters = useRef<Record<string, (t: string) => void>>({});
  const bottom = useRef<HTMLDivElement>(null);
  const thread = threads?.find((t) => t.id === threadId);
  const reloadAll = () => { reloadThreads(); reloadProjects(); };

  const loadMsgs = useCallback(async (id: string | null) => {
    if (!id) return setMsgs([]);
    setMsgs((await api.get(`/chat/messages?thread_id=${id}`)).data);
  }, [api]);
  const autoPicked = useRef(false);
  useEffect(() => {
    if (threads && !autoPicked.current) { autoPicked.current = true; setThreadId(threads.filter((t) => !t.archived)[0]?.id || null); }
  }, [threads]);
  useEffect(() => { loadMsgs(threadId); }, [threadId, loadMsgs]);
  useEffect(() => { bottom.current?.scrollIntoView({ behavior: "smooth" }); }, [msgs, live]);
  useEffect(() => {
    const start = () => setVoice(true);
    if (params.get("voz") === "1") { setVoice(true); setParams({}, { replace: true }); }
    window.addEventListener("krai-wake", start);
    return () => window.removeEventListener("krai-wake", start);
  }, [params, setParams]);

  useLiveEvent((ev) => {
    if (ev.type !== "chat") return;
    setLive((l: any) => {
      const cur = l && l.task_id === ev.task_id ? l : { task_id: ev.task_id, text: "", plan: [], shots: [], tools: [] };
      if (ev.kind === "delta") return { ...cur, text: cur.text + ev.text };
      if (ev.kind === "plan") return { ...cur, plan: ev.plan };
      if (ev.kind === "shot") return { ...cur, shots: [...cur.shots, ev.shot_id] };
      if (ev.kind === "tool") return { ...cur, tools: [...cur.tools, ev.name] };
      return cur;
    });
    if (ev.kind === "done") {
      setLive(null);
      if (ev.thread_id === threadId) loadMsgs(threadId);
      reloadThreads();
      const w = waiters.current[ev.task_id];
      if (w) { delete waiters.current[ev.task_id]; w(ev.text); } else if (speakOn && !voice) speak(ev.text);
    }
  });

  const send = async (t: string, attach: any[] = []) => {
    const r = await api.post("/chat", { text: t, thread_id: threadId, attachments: attach.map((f) => f.id) });
    if (r.data.thread_id !== threadId) { setThreadId(r.data.thread_id); reloadThreads(); }
    setMsgs((m) => [...m, { id: `tmp-${Date.now()}`, role: "user", content: t, attachments: attach }]);
    setLive({ task_id: r.data.task_id, text: "", plan: [], shots: [], tools: [] });
    return r.data.task_id as string;
  };
  const submit = async () => {
    if (!text.trim() && !files.length) return;
    const t = text, a = files;
    setText(""); setFiles([]);
    try { await send(t, a); } catch (e) { toast.error(errMsg(e)); }
  };
  const ask = useCallback(async (t: string) => {
    const id = await send(t);
    return await new Promise<string>((res) => { waiters.current[id] = res; });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [threadId]);
  const closeVoice = useCallback(() => setVoice(false), []);
  const upload = async (list: FileList | null) => {
    if (!list?.length) return;
    setUploading(true);
    try {
      for (const f of Array.from(list)) {
        const fd = new FormData();
        fd.append("file", f);
        fd.append("folder", "/Chat");
        const r = await api.post("/cloud/upload", fd);
        setFiles((x) => [...x, r.data]);
      }
    } catch (e) { toast.error(errMsg(e)); } finally { setUploading(false); }
  };
  const patch = async (body: any) => { try { await api.patch(`/threads/${threadId}`, body); reloadAll(); } catch (e) { toast.error(errMsg(e)); } };

  return (
    <div>
      <div className="mb-6 fade-up">
        <h1 className="text-3xl sm:text-4xl lg:text-5xl font-black tracking-tight">Agente KRAI</h1>
        <p className="text-slate-400 mt-2">Tus conversaciones, proyectos y archivos.</p>
        <div className="flex gap-2 mt-4">
          <Button onClick={() => { setThreadId(null); setMsgs([]); }} className="bg-[#C6F432] text-[#090A0C]" data-testid="thread-new-btn"><MessageSquarePlus className="h-4 w-4 mr-1" />Nuevo hilo</Button>
          <Button onClick={() => setSheet(true)} className="bg-[#C6F432] text-[#090A0C]" data-testid="projects-open-btn"><FolderOpen className="h-4 w-4 mr-1" />Proyectos</Button>
        </div>
      </div>
      <div className="grid lg:grid-cols-12 gap-4">
        <div className="lg:col-span-8 panel flex flex-col h-[calc(100vh-19rem)] min-h-[460px]">
          <div className="flex items-center gap-2 px-4 py-3 border-b border-[#222B3D]">
            <span className="font-display font-bold truncate flex-1 uppercase" data-testid="thread-title">{thread?.title || "Nuevo hilo"}</span>
            {thread && (
              <>
                <Select value={thread.project_id || "none"} onValueChange={(v) => patch({ project_id: v === "none" ? null : v, move: true })}>
                  <SelectTrigger className="w-40 h-9" data-testid="thread-project-select"><SelectValue /></SelectTrigger>
                  <SelectContent><SelectItem value="none">Sin proyecto</SelectItem>{(projects || []).filter((p) => !p.archived).map((p) => <SelectItem key={p.id} value={p.id}>{p.name}</SelectItem>)}</SelectContent>
                </Select>
                <button aria-label="Archivar" data-testid="thread-archive-btn" onClick={() => patch({ archived: !thread.archived })}>{thread.archived ? <ArchiveRestore className="h-5 w-5 text-slate-400" /> : <Archive className="h-5 w-5 text-slate-400" />}</button>
                <button aria-label="Borrar hilo" data-testid="thread-delete-btn" onClick={async () => { if (window.confirm("¿Borrar este hilo y sus mensajes?")) { await api.delete(`/threads/${thread.id}`); setThreadId(null); setMsgs([]); reloadAll(); } }}><Trash2 className="h-5 w-5 text-slate-400 hover:text-[#FF3366]" /></button>
              </>
            )}
          </div>
          <div className="flex-1 overflow-auto p-4 sm:p-5 space-y-4" data-testid="chat-messages">
            {msgs.length === 0 && !live && <div className="text-center py-16 text-slate-400 text-sm"><Bot className="h-8 w-8 mx-auto mb-3 text-[#C6F432]" />Pídele algo, adjunta archivos o pulsa el botón de voz para hablar con él.</div>}
            {msgs.map((m) => (
              <div key={m.id} className={`flex ${m.role === "user" ? "justify-end" : ""}`}>
                <div className={`max-w-[85%] rounded-xl px-4 py-3 text-sm whitespace-pre-wrap ${m.role === "user" ? "bg-[#1B2232]" : "bg-[#141822] border border-[#222B3D]"}`} data-testid={`chat-msg-${m.role}`}>
                  {m.content}
                  {(m.attachments || []).length > 0 && <div className="flex flex-wrap gap-1 mt-2">{m.attachments.map((f: any) => <span key={f.id} className="telemetry text-[#C6F432] border-[#C6F432]/30 normal-case tracking-normal">{f.name}</span>)}</div>}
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
          <div className="border-t border-[#222B3D] p-3">
            {files.length > 0 && <div className="flex flex-wrap gap-2 mb-2" data-testid="chat-attachments">{files.map((f) => (
              <span key={f.id} className="telemetry text-slate-200 border-[#323F58] normal-case tracking-normal flex items-center gap-1">{f.name} · {fmtSize(f.size)}
                <button aria-label="Quitar" onClick={() => setFiles((x) => x.filter((y) => y.id !== f.id))}><X className="h-3 w-3" /></button></span>))}</div>}
            <form className="flex gap-2 items-end" onSubmit={(e) => { e.preventDefault(); submit(); }}>
              <Textarea value={text} onChange={(e) => setText(e.target.value)} rows={1} placeholder="Escribe un mensaje" className="min-h-10 resize-none"
                onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(); } }} data-testid="agent-chat-input" />
              <label className="h-10 w-10 shrink-0 rounded-lg border border-[#222B3D] grid place-items-center cursor-pointer hover:border-[#323F58]" aria-label="Adjuntar archivos" data-testid="chat-attach-btn">
                {uploading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Paperclip className="h-4 w-4" />}
                <input type="file" multiple hidden onChange={(e) => { upload(e.target.files); e.target.value = ""; }} data-testid="chat-attach-input" />
              </label>
              <button type="button" onClick={() => setVoice(true)} aria-label="Conversación por voz" data-testid="voice-mode-btn" className="h-10 w-10 shrink-0 rounded-lg border border-[#222B3D] grid place-items-center hover:border-[#C6F432]"><AudioLines className="h-4 w-4" /></button>
              <VoiceButton onText={(t) => setText((x) => (x ? x + " " : "") + t)} testid="chat-voice-btn" />
              <Button type="submit" disabled={(!text.trim() && !files.length) || uploading} className="h-10 bg-[#C6F432] text-[#090A0C]" data-testid="agent-chat-send-btn"><Send className="h-4 w-4" /></Button>
            </form>
            <button onClick={() => { localStorage.setItem("krai-speak", speakOn ? "0" : "1"); setSpeakOn(!speakOn); }} className="mt-2 ml-auto flex items-center gap-1.5 text-xs text-slate-400" data-testid="speak-replies-toggle">
              {speakOn ? <Volume2 className="h-4 w-4 text-[#C6F432]" /> : <VolumeX className="h-4 w-4" />}Escuchar respuesta
            </button>
          </div>
        </div>
        <div className="lg:col-span-4"><WakeSettings /><Memory /></div>
      </div>
      <ProjectsSheet open={sheet} onOpenChange={setSheet} projects={projects || []} threads={threads || []} current={threadId} onOpen={setThreadId} reload={reloadAll} />
      <VoiceMode open={voice} onClose={closeVoice} ask={ask} />
    </div>
  );
}
