import React, { useCallback, useEffect, useRef, useState } from "react";
import { AudioLines, X } from "lucide-react";
import { useApi } from "@/lib/api";

export function speak(text: string, onEnd?: () => void) {
  const synth = window.speechSynthesis;
  if (!synth || !text) { onEnd?.(); return; }
  synth.cancel();
  const u = new SpeechSynthesisUtterance(text.replace(/[*#`_>]/g, "").slice(0, 1200));
  u.lang = "es-ES";
  const v = synth.getVoices().find((x) => x.lang.startsWith("es"));
  if (v) u.voice = v;
  u.onend = () => onEnd?.();
  u.onerror = () => onEnd?.();
  synth.speak(u);
}

async function recordUntilSilence(stream: MediaStream, abort: { current: boolean }): Promise<Blob | null> {
  const ctx = new AudioContext();
  const src = ctx.createMediaStreamSource(stream);
  const an = ctx.createAnalyser();
  an.fftSize = 1024;
  src.connect(an);
  const mr = new MediaRecorder(stream);
  const chunks: Blob[] = [];
  mr.ondataavailable = (e) => chunks.push(e.data);
  const done = new Promise<void>((res) => (mr.onstop = () => res()));
  mr.start();
  const buf = new Uint8Array(an.fftSize);
  let spoke = false, quietSince = 0;
  const t0 = Date.now();
  await new Promise<void>((res) => {
    const tick = () => {
      if (abort.current || Date.now() - t0 > 20000) return res();
      an.getByteTimeDomainData(buf);
      let sum = 0;
      for (const b of buf) sum += (b - 128) ** 2;
      const rms = Math.sqrt(sum / buf.length);
      if (rms > 6) { spoke = true; quietSince = 0; } else if (spoke) { quietSince = quietSince || Date.now(); if (Date.now() - quietSince > 1300) return res(); }
      if (!spoke && Date.now() - t0 > 9000) return res();
      requestAnimationFrame(tick);
    };
    tick();
  });
  mr.stop();
  await done;
  ctx.close();
  return spoke && !abort.current ? new Blob(chunks, { type: mr.mimeType || "audio/webm" }) : null;
}

export default function VoiceMode({ open, onClose, ask }: { open: boolean; onClose: () => void; ask: (text: string) => Promise<string> }) {
  const api = useApi();
  const [state, setState] = useState<"listening" | "thinking" | "speaking" | "idle">("idle");
  const [heard, setHeard] = useState("");
  const [reply, setReply] = useState("");
  const askRef = useRef(ask);
  askRef.current = ask;
  const closeRef = useRef(onClose);
  closeRef.current = onClose;

  const loop = useCallback(async (abort: { current: boolean }) => {
    let stream: MediaStream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); } catch { setReply("No se pudo usar el micrófono."); return; }
    while (!abort.current) {
      setState("listening");
      const blob = await recordUntilSilence(stream, abort);
      if (abort.current) break;
      if (!blob) continue;
      setState("thinking");
      const fd = new FormData();
      fd.append("file", blob, (blob.type || "").includes("mp4") ? "voz.mp4" : "voz.webm");
      let text = "";
      try { text = (await api.post("/transcribe", fd)).data.text?.trim(); } catch { continue; }
      if (!text) continue;
      setHeard(text);
      if (/^(adiós|adios|termina|terminar|salir|cerrar)\b/i.test(text)) break;
      const answer = await askRef.current(text);
      if (abort.current) break;
      setReply(answer);
      setState("speaking");
      await new Promise<void>((res) => speak(answer, res));
    }
    stream.getTracks().forEach((t) => t.stop());
    setState("idle");
    if (!abort.current) closeRef.current();
  }, [api]);

  useEffect(() => {
    if (!open) return;
    const session = { current: false };
    (window as any).__kraiVoiceActive = true;
    setHeard(""); setReply("");
    loop(session);
    return () => { session.current = true; window.speechSynthesis?.cancel(); (window as any).__kraiVoiceActive = false; };
  }, [open, loop]);

  if (!open) return null;
  const label = { listening: "Te escucho…", thinking: "Pensando…", speaking: "Respondiendo…", idle: "" }[state];
  return (
    <div className="fixed inset-0 z-[60] bg-[#07080A]/95 backdrop-blur-xl flex flex-col items-center justify-center p-6 text-center" data-testid="voice-mode-overlay">
      <button onClick={() => onClose()} className="absolute top-5 right-5 h-11 w-11 rounded-full border border-[#222B3D] grid place-items-center" aria-label="Terminar conversación" data-testid="voice-mode-close-btn"><X className="h-5 w-5" /></button>
      <div className={`h-40 w-40 rounded-full grid place-items-center transition-colors duration-300 ${state === "listening" ? "bg-[#C6F432] shadow-[0_0_60px_rgba(198,244,50,0.5)] animate-pulse" : state === "speaking" ? "bg-[#00E5FF] shadow-[0_0_60px_rgba(0,229,255,0.4)]" : "bg-[#141822]"}`}>
        <AudioLines className={`h-14 w-14 ${state === "thinking" || state === "idle" ? "text-slate-400" : "text-[#090A0C]"}`} />
      </div>
      <p className="mt-8 font-display font-bold text-2xl" data-testid="voice-mode-state">{label}</p>
      {heard && <p className="mt-4 text-slate-400 max-w-xl" data-testid="voice-mode-heard">«{heard}»</p>}
      {reply && <p className="mt-4 text-slate-200 max-w-xl line-clamp-6" data-testid="voice-mode-reply">{reply}</p>}
      <p className="mt-10 font-mono text-xs text-slate-500">Habla con normalidad. Di «adiós» o pulsa la X para terminar.</p>
    </div>
  );
}
