import React, { useState } from "react";
import { OctagonX, Play } from "lucide-react";
import { toast } from "sonner";
import { errMsg, useApi } from "@/lib/api";
import { useLive } from "@/lib/live";

export default function StopButton() {
  const api = useApi();
  const { stopped, setStopped } = useLive();
  const [busy, setBusy] = useState(false);
  const toggle = async () => {
    setBusy(true);
    try {
      const r = await api.post(stopped ? "/resume" : "/stop");
      setStopped(r.data.stopped);
      r.data.stopped ? toast.error("Parada de emergencia: todo detenido") : toast.success("Agente reanudado");
    } catch (e) {
      toast.error(errMsg(e));
    } finally {
      setBusy(false);
    }
  };
  if (stopped)
    return (
      <button onClick={toggle} disabled={busy} data-testid="emergency-resume-btn"
        className="flex items-center gap-2 px-3 sm:px-4 py-2 rounded-lg font-mono font-bold text-xs tracking-wider border border-[#C6F432]/50 text-[#C6F432] hover:bg-[#C6F432]/10 active:scale-95 transition-transform">
        <Play className="h-4 w-4" /><span className="hidden sm:inline">REANUDAR</span>
      </button>
    );
  return (
    <button onClick={toggle} disabled={busy} data-testid="emergency-stop-global-btn" aria-label="Parar todo"
      className="flex items-center gap-2 whitespace-nowrap px-3 sm:px-4 py-2 rounded-lg bg-[#FF3366] hover:bg-[#E02454] text-white font-mono font-bold text-xs tracking-wider shadow-[0_0_15px_rgba(255,51,102,0.4)] border border-[#FF6688] active:scale-95 transition-transform">
      <OctagonX className="h-4 w-4" />PARAR TODO
    </button>
  );
}
