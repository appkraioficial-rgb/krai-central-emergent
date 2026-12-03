import React, { useState } from "react";
import { ShieldAlert, Check, X } from "lucide-react";
import { toast } from "sonner";
import { errMsg, useApi } from "@/lib/api";
import { useLive } from "@/lib/live";

const LABEL: Record<string, string> = {
  delete: "Borrar", run_command: "Ejecutar comando", install: "Instalar", send_external: "Enviar fuera", use_credential: "Usar credencial",
};

export default function ConfirmationsDock() {
  const api = useApi();
  const { confirmations, refreshConfirmations } = useLive();
  const [busy, setBusy] = useState<string | null>(null);
  if (!confirmations.length) return null;
  const answer = async (id: string, approve: boolean) => {
    setBusy(id);
    try {
      await api.post(`/confirmations/${id}`, { approve });
      toast(approve ? "Acción aprobada" : "Acción rechazada");
    } catch (e) {
      toast.error(errMsg(e));
    } finally {
      setBusy(null);
      refreshConfirmations();
    }
  };
  return (
    <div className="fixed z-50 right-3 left-3 sm:left-auto bottom-20 lg:bottom-6 sm:w-[380px] space-y-3" data-testid="confirmations-dock">
      {confirmations.slice(0, 3).map((c) => (
        <div key={c.id} className="panel border-[#FFB800]/50 shadow-[0_0_24px_rgba(255,184,0,0.15)] p-4 fade-up" data-testid={`confirmation-card-${c.id}`}>
          <div className="flex items-center gap-2 text-[#FFB800] font-mono text-xs tracking-widest uppercase">
            <ShieldAlert className="h-4 w-4" />Confirmación · {LABEL[c.action] || c.action}
          </div>
          <p className="mt-2 text-sm text-slate-200">{c.reason}</p>
          {c.context && <p className="text-xs text-slate-500 mt-1">{c.context}</p>}
          <pre className="terminal mt-3 max-h-24 overflow-auto whitespace-pre-wrap">{JSON.stringify(c.params, null, 1)}</pre>
          <div className="flex gap-2 mt-3">
            <button disabled={busy === c.id} onClick={() => answer(c.id, true)} data-testid="security-confirm-approve-btn"
              className="flex-1 flex items-center justify-center gap-1.5 py-2 rounded-lg bg-[#C6F432] text-[#090A0C] font-semibold text-sm hover:bg-[#B3DE27]">
              <Check className="h-4 w-4" />Aprobar
            </button>
            <button disabled={busy === c.id} onClick={() => answer(c.id, false)} data-testid="security-confirm-reject-btn"
              className="flex-1 flex items-center justify-center gap-1.5 py-2 rounded-lg border border-[#FF3366]/50 text-[#FF3366] text-sm hover:bg-[#FF3366]/10">
              <X className="h-4 w-4" />Rechazar
            </button>
          </div>
        </div>
      ))}
    </div>
  );
}
