import React, { useState } from "react";
import { Check, Copy, ExternalLink, RefreshCw, Speaker } from "lucide-react";
import { toast } from "sonner";
import { PageHeader } from "@/components/Layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { API, errMsg, fmtDate, useApi, useFetch } from "@/lib/api";

const CARRIERS = ["haz {orden}", "que {orden}", "ejecuta {orden}", "abre {orden}", "copia {orden}", "busca {orden}", "manda {orden}",
  "pon {orden}", "dile {orden}", "por favor {orden}", "quiero {orden}", "dime {orden}", "captura {orden}"];
const MODEL = {
  interactionModel: {
    languageModel: {
      invocationName: "agente krai",
      intents: [
        { name: "OrdenIntent", slots: [{ name: "orden", type: "AMAZON.SearchQuery" }], samples: CARRIERS },
        { name: "StopAllIntent", slots: [], samples: ["para todo", "pare todo", "detén todo", "detenlo todo", "parar todo", "que pare todo"] },
        { name: "AMAZON.CancelIntent", samples: [] }, { name: "AMAZON.HelpIntent", samples: [] },
        { name: "AMAZON.StopIntent", samples: [] }, { name: "AMAZON.NavigateHomeIntent", samples: [] },
      ],
      types: [],
    },
  },
};

function CopyBox({ value, testid }: { value: string; testid: string }) {
  const [ok, setOk] = useState(false);
  return (
    <div className="terminal flex items-start gap-2 break-all">
      <pre className="flex-1 whitespace-pre-wrap max-h-48 overflow-auto" data-testid={testid}>{value}</pre>
      <button aria-label="Copiar" data-testid={`${testid}-copy`} onClick={() => { navigator.clipboard.writeText(value); setOk(true); setTimeout(() => setOk(false), 1500); }}>
        {ok ? <Check className="h-4 w-4 text-[#C6F432]" /> : <Copy className="h-4 w-4 text-slate-400" />}
      </button>
    </div>
  );
}

const Step = ({ n, title, children }: any) => (
  <section className="panel p-5 sm:p-6">
    <div className="flex items-center gap-3 mb-3"><span className="font-mono text-sm text-[#090A0C] bg-[#C6F432] h-7 w-7 rounded grid place-items-center font-bold">{n}</span><h3 className="font-display font-bold text-lg">{title}</h3></div>
    <div className="text-sm text-slate-300 space-y-3">{children}</div>
  </section>
);

export default function Alexa() {
  const api = useApi();
  const { data, reload } = useFetch<any>("/alexa");
  const [skill, setSkill] = useState<string | null>(null);
  if (!data) return null;
  const skillValue = skill ?? data.skill_id ?? "";
  const url = data.token ? `${API}/alexa/hook/${data.token}` : "";
  const gen = async () => { try { await api.post("/alexa/token"); reload(); toast.success("Enlace generado"); } catch (e) { toast.error(errMsg(e)); } };
  return (
    <div>
      <PageHeader eyebrow="Voz" title="Alexa">
        <span className={`telemetry ${data.configured ? "text-[#C6F432] border-[#C6F432]/40" : "text-slate-400 border-slate-600"}`} data-testid="alexa-status">{data.configured ? (data.skill_id ? "Conectada" : "Falta el ID de skill") : "Sin conectar"}</span>
      </PageHeader>
      <div className="panel p-5 mb-4 flex gap-3 text-sm text-slate-300"><Speaker className="h-5 w-5 text-[#00E5FF] shrink-0" />
        <p>Habla con tu agente desde cualquier Echo: <span className="text-[#C6F432]">«Alexa, pide a agente krai que haga una captura del PC del estudio»</span>. Las acciones peligrosas siguen pidiendo confirmación en la app. «Alexa, pide a agente krai que pare todo» activa la parada de emergencia.</p>
      </div>
      <div className="grid lg:grid-cols-2 gap-4">
        <Step n={1} title="Genera tu enlace privado">
          <p>Es la dirección a la que Alexa enviará tus órdenes. Si la regeneras, la anterior deja de funcionar.</p>
          {url && <CopyBox value={url} testid="alexa-endpoint-url" />}
          <Button onClick={gen} variant={url ? "outline" : "default"} className={url ? "" : "bg-[#C6F432] text-[#090A0C]"} data-testid="alexa-generate-btn"><RefreshCw className="h-4 w-4 mr-1" />{url ? "Regenerar" : "Generar enlace"}</Button>
        </Step>
        <Step n={2} title="Crea tu skill privada en Amazon (gratis)">
          <ol className="list-decimal list-inside space-y-1.5">
            <li>Entra en <a className="text-[#00E5FF]" href="https://developer.amazon.com/alexa/console/ask" target="_blank" rel="noreferrer">Alexa Developer Console <ExternalLink className="inline h-3 w-3" /></a> con la misma cuenta de Amazon de tu Echo.</li>
            <li>Create Skill → nombre «Agente KRAI», idioma <b>Spanish (ES)</b>, tipo <b>Custom</b>, alojamiento <b>Provision your own</b>, plantilla <b>Start from scratch</b>.</li>
            <li>En <b>Interaction Model → JSON Editor</b> pega el modelo del paso 3 y pulsa Save y Build.</li>
            <li>En <b>Endpoint</b> elige HTTPS, pega tu enlace del paso 1 y en el certificado marca «My development endpoint is a sub-domain of a domain that has a wildcard certificate».</li>
            <li>En <b>Test</b> activa «Development». La skill queda solo para tu cuenta: no hace falta publicarla.</li>
          </ol>
        </Step>
        <Step n={3} title="Modelo de interacción (cópialo)">
          <CopyBox value={JSON.stringify(MODEL, null, 2)} testid="alexa-model-json" />
        </Step>
        <Step n={4} title="Protege el enlace con tu ID de skill">
          <p>Cópialo de la lista de skills (empieza por amzn1.ask.skill.). Así solo tu skill puede dar órdenes.</p>
          <div className="flex gap-2">
            <Input value={skillValue} onChange={(e) => setSkill(e.target.value)} placeholder="amzn1.ask.skill.…" className="font-mono text-xs" data-testid="alexa-skill-id-input" />
            <Button disabled={skill === null} className="bg-[#C6F432] text-[#090A0C]" data-testid="alexa-skill-save-btn"
              onClick={async () => { try { await api.put("/alexa", { skill_id: skillValue.trim() }); toast.success(skillValue ? "ID guardado" : "ID quitado"); setSkill(null); reload(); } catch (e) { toast.error(errMsg(e)); } }}>Guardar</Button>
          </div>
          <p className="font-mono text-[11px] text-slate-500">Último uso: {fmtDate(data.last_used_at)}</p>
        </Step>
      </div>
    </div>
  );
}
