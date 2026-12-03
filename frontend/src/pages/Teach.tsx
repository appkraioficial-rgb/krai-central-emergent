import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Circle, Loader2, Sparkles, Square } from "lucide-react";
import { toast } from "sonner";
import { PageHeader } from "@/components/Layout";
import { VoiceButton } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { errMsg, useApi, useFetch } from "@/lib/api";

function Step({ n, title, children }: { n: number; title: string; children: React.ReactNode }) {
  return (
    <section className="panel p-5 sm:p-6 fade-up">
      <div className="flex items-center gap-3 mb-4"><span className="font-mono text-sm text-[#090A0C] bg-[#C6F432] h-7 w-7 rounded grid place-items-center font-bold">{n}</span><h3 className="font-display font-bold text-lg">{title}</h3></div>
      {children}
    </section>
  );
}

export default function Teach() {
  const api = useApi();
  const navigate = useNavigate();
  const { data: devices } = useFetch<any[]>("/devices");
  const [dev, setDev] = useState("");
  const [recording, setRecording] = useState(false);
  const [events, setEvents] = useState<any[]>([]);
  const [explanation, setExplanation] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const call = async (key: string, fn: () => Promise<any>) => {
    setBusy(key);
    try { return await fn(); } catch (e) { toast.error(errMsg(e)); } finally { setBusy(null); }
  };
  const start = () => call("rec", async () => { await api.post("/teach/record/start", { device_id: dev }); setRecording(true); setEvents([]); toast("Grabando en el PC: haz la tarea una vez"); });
  const stop = () => call("rec", async () => { const r = await api.post("/teach/record/stop", { device_id: dev }); setRecording(false); setEvents(r.data.events || []); toast.success(`${(r.data.events || []).length} acciones grabadas`); });
  const convert = () => call("convert", async () => {
    const r = await api.post("/teach/convert", { device_id: dev || null, events, explanation, name });
    toast.success("Habilidad creada. Revisa los pasos.");
    navigate(`/habilidades/${r.data.id}`);
  });
  return (
    <div>
      <PageHeader eyebrow="Modo enseñar" title="Enseña una tarea" />
      <div className="grid lg:grid-cols-2 gap-4">
        <Step n={1} title="Grábala una vez en tu PC">
          <Select value={dev} onValueChange={setDev} disabled={recording}>
            <SelectTrigger data-testid="teach-device-select"><SelectValue placeholder="Elige el PC donde la harás" /></SelectTrigger>
            <SelectContent>{(devices || []).filter((d) => !d.revoked).map((d) => <SelectItem key={d.id} value={d.id} disabled={!d.online}>{d.name}{d.online ? "" : " (apagado)"}</SelectItem>)}</SelectContent>
          </Select>
          <div className="flex gap-2 mt-4">
            {!recording ? (
              <Button onClick={start} disabled={!dev || !!busy} className="bg-[#FF3366] text-white hover:bg-[#E02454]" data-testid="teach-record-start-btn">
                {busy === "rec" ? <Loader2 className="h-4 w-4 mr-2 animate-spin" /> : <Circle className="h-4 w-4 mr-2 fill-current" />}Empezar a grabar
              </Button>
            ) : (
              <Button onClick={stop} disabled={!!busy} variant="outline" className="border-[#FF3366] text-[#FF3366]" data-testid="teach-record-stop-btn">
                <Square className="h-4 w-4 mr-2" />Terminar grabación
              </Button>
            )}
          </div>
          {recording && <p className="mt-3 font-mono text-xs text-[#FF3366] flex items-center gap-2"><span className="h-2 w-2 rounded-full bg-[#FF3366] pulse-dot" />Grabando clics, teclas y ventanas…</p>}
          {events.length > 0 && (
            <div className="terminal mt-4 max-h-56 overflow-auto" data-testid="teach-events-list">
              {events.slice(0, 80).map((e, i) => <div key={i}><span className="text-[#00E5FF]">{e.t}s</span> {e.kind} {e.text || e.key || `(${e.x},${e.y})`} <span className="text-slate-500">{e.window}</span></div>)}
            </div>
          )}
          <p className="text-xs text-slate-500 mt-3">¿No puedes grabar ahora? Explícala solo con texto o voz en el paso 2.</p>
        </Step>
        <Step n={2} title="Explícala con texto o voz">
          <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Nombre, p. ej. «Revelar sesión en Lightroom»" className="mb-3" data-testid="teach-name-input" />
          <Textarea value={explanation} onChange={(e) => setExplanation(e.target.value)} rows={7} data-testid="teach-explanation-input"
            placeholder="Ej.: Creo un catálogo nuevo con el nombre del cliente, importo la carpeta de la sesión, aplico el preset «Boda cálida» y exporto en JPG a la carpeta Entregas." />
          <div className="flex gap-2 mt-3 items-center">
            <VoiceButton onText={(t) => setExplanation((x) => (x ? x + " " : "") + t)} testid="teach-voice-input-btn" />
            <span className="text-xs text-slate-500">Lo que cambia cada vez (carpeta, preset…) se convertirá en variables.</span>
          </div>
        </Step>
      </div>
      <div className="mt-4 panel p-5 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 border-[#C6F432]/40">
        <p className="text-sm text-slate-300"><span className="font-semibold text-white">3. Conviértela en habilidad.</span> El agente crea pasos editables y variables. Después podrás corregirla.</p>
        <Button onClick={convert} disabled={!!busy || (!events.length && !explanation.trim())} className="bg-[#C6F432] text-[#090A0C]" data-testid="teach-convert-btn">
          {busy === "convert" ? <Loader2 className="h-4 w-4 mr-2 animate-spin" /> : <Sparkles className="h-4 w-4 mr-2" />}Crear habilidad
        </Button>
      </div>
    </div>
  );
}
