import { useEffect } from "react";
import { useNavigate } from "react-router-dom";

export const WAKE_KEY = "krai-wake-enabled";
export const WAKE_PHRASE_KEY = "krai-wake-phrase";
export const wakeSupported = () => !!((window as any).SpeechRecognition || (window as any).webkitSpeechRecognition);
const norm = (s: string) => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9ñ ]/g, " ").replace(/\s+/g, " ").trim();

// Listens for the wake phrase while the app is open; starts voice mode on the agent page.
export default function WakeWord() {
  const navigate = useNavigate();
  useEffect(() => {
    const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SR || localStorage.getItem(WAKE_KEY) !== "1") return;
    const phrase = norm(localStorage.getItem(WAKE_PHRASE_KEY) || "hola krai");
    let stopped = false;
    let rec: any = null;
    const start = () => {
      if (stopped) return;
      if ((window as any).__kraiVoiceActive) { setTimeout(start, 1500); return; }
      rec = new SR();
      rec.lang = "es-ES";
      rec.continuous = true;
      rec.interimResults = true;
      rec.onresult = (e: any) => {
        for (let i = e.resultIndex; i < e.results.length; i++) {
          const heard = norm(e.results[i][0].transcript).replace(/cry|crai|kra i|cray/g, "krai");
          if (heard.includes(phrase)) {
            rec.onend = null;
            rec.stop();
            navigate("/chat?voz=1");
            window.dispatchEvent(new Event("krai-wake"));
            setTimeout(start, 4000);
            return;
          }
        }
      };
      rec.onend = () => setTimeout(start, 500);
      rec.onerror = () => {};
      try { rec.start(); } catch { setTimeout(start, 2000); }
    };
    start();
    const onChange = () => { stopped = true; rec?.stop(); };
    window.addEventListener("krai-wake-config", onChange);
    return () => { stopped = true; if (rec) { rec.onend = null; rec.stop(); } window.removeEventListener("krai-wake-config", onChange); };
  }, [navigate]);
  return null;
}
