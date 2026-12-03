import React, { useEffect, useRef, useState } from "react";
import { Loader2, Mic, Square } from "lucide-react";
import { toast } from "sonner";
import { errMsg, STATUS_COLOR, STATUS_LABEL, useApi } from "@/lib/api";

export function StatusBadge({ status, testid }: { status: string; testid?: string }) {
  return <span className={`telemetry ${STATUS_COLOR[status] || "text-slate-300 border-slate-600"}`} data-testid={testid}>{STATUS_LABEL[status] || status}</span>;
}

export function OnlineDot({ online }: { online: boolean }) {
  return (
    <span className={`inline-flex items-center gap-1.5 font-mono text-[10px] tracking-widest uppercase ${online ? "text-[#10B981]" : "text-slate-500"}`}>
      <span className={`h-2 w-2 rounded-full ${online ? "bg-[#10B981] pulse-dot" : "bg-slate-600"}`} />
      {online ? "En línea" : "Apagado"}
    </span>
  );
}

export function Shot({ id, className = "", testid }: { id: string; className?: string; testid?: string }) {
  const api = useApi();
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    let u: string | null = null;
    api.get(`/screenshots/${id}`, { responseType: "blob" }).then((r) => {
      u = URL.createObjectURL(r.data);
      setUrl(u);
    }).catch(() => {});
    return () => { if (u) URL.revokeObjectURL(u); };
  }, [api, id]);
  if (!url) return <div className={`bg-[#07080A] animate-pulse rounded-lg ${className}`} />;
  return (
    <a href={url} target="_blank" rel="noreferrer" data-testid={testid}>
      <img src={url} alt="Captura de pantalla" className={`rounded-lg border border-[#222B3D] object-contain bg-black ${className}`} />
    </a>
  );
}

export function VoiceButton({ onText, testid = "voice-input-btn" }: { onText: (t: string) => void; testid?: string }) {
  const api = useApi();
  const [state, setState] = useState<"idle" | "rec" | "busy">("idle");
  const rec = useRef<MediaRecorder | null>(null);
  const start = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const chunks: Blob[] = [];
      const mr = new MediaRecorder(stream);
      mr.ondataavailable = (e) => chunks.push(e.data);
      mr.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        setState("busy");
        try {
          const fd = new FormData();
          const type = mr.mimeType || "audio/webm";
          fd.append("file", new Blob(chunks, { type }), type.includes("mp4") ? "voz.mp4" : "voz.webm");
          const r = await api.post("/transcribe", fd);
          onText(r.data.text);
        } catch (e) {
          toast.error(errMsg(e));
        } finally {
          setState("idle");
        }
      };
      mr.start();
      rec.current = mr;
      setState("rec");
    } catch {
      toast.error("No se pudo usar el micrófono");
    }
  };
  return (
    <button type="button" onClick={() => (state === "rec" ? rec.current?.stop() : start())} disabled={state === "busy"} data-testid={testid}
      aria-label="Dictar por voz"
      className={`h-10 px-3 rounded-lg border flex items-center gap-2 text-sm transition-colors ${state === "rec" ? "border-[#FF3366] text-[#FF3366] bg-[#FF3366]/10" : "border-[#222B3D] text-slate-300 hover:border-[#323F58]"}`}>
      {state === "busy" ? <Loader2 className="h-4 w-4 animate-spin" /> : state === "rec" ? <Square className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
      <span className="hidden sm:inline">{state === "rec" ? "Parar" : state === "busy" ? "Transcribiendo" : "Voz"}</span>
    </button>
  );
}

export function Empty({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <div className="panel p-10 text-center border-dashed">
      <p className="font-display font-bold text-lg">{title}</p>
      {children && <div className="text-sm text-slate-400 mt-2">{children}</div>}
    </div>
  );
}
