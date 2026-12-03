import React, { useState } from "react";
import { Cpu, KeyRound, Loader2, Radar, Trash2, Zap } from "lucide-react";
import { toast } from "sonner";
import { PageHeader } from "@/components/Layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { errMsg, useApi, useFetch } from "@/lib/api";

function ActiveCard({ active }: { active: any }) {
  return (
    <div className="panel p-6 border-[#C6F432]/40 shadow-[0_0_20px_rgba(198,244,50,0.08)]" data-testid="engine-active-card">
      <p className="eyebrow mb-2">En uso</p>
      <p className="font-display font-black text-2xl sm:text-3xl" data-testid="engine-active-name">{active.model}</p>
      <p className="font-mono text-xs text-slate-400 mt-2">
        {active.provider === "local" ? `Modelo local · ${active.server} en tu PC` : `${active.provider} · ${active.key_source === "own" ? "tu clave" : "clave universal de Emergent"}`}
      </p>
      {active.provider === "local" && <p className="text-xs text-[#FFB800] mt-3">Con un modelo local el agente conversa, pero no controla los PCs ni mira la pantalla: para eso usa un motor en la nube.</p>}
    </div>
  );
}

export default function Engines() {
  const api = useApi();
  const { data, reload } = useFetch<any>("/engines");
  const { data: devices } = useFetch<any[]>("/devices");
  const [sel, setSel] = useState<any>(null);
  const [keyProv, setKeyProv] = useState("openai");
  const [key, setKey] = useState("");
  const [dev, setDev] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [test, setTest] = useState<any>(null);
  if (!data) return null;
  const choice = sel || data.active;
  const wrap = async (k: string, fn: () => Promise<any>) => { setBusy(k); try { await fn(); } catch (e) { toast.error(errMsg(e)); } finally { setBusy(null); } };
  const cloudValue = choice.provider !== "local" ? `${choice.provider}|${choice.model}` : "";
  return (
    <div>
      <PageHeader eyebrow="Agente" title="Motores IA" />
      <p className="text-slate-400 -mt-4 mb-6">Elige el motor del chat, configura proveedores y detecta los modelos de tus equipos.</p>
      <div className="grid lg:grid-cols-3 gap-4">
        <ActiveCard active={data.active} />
        <div className="panel p-6 lg:col-span-2" data-testid="engine-picker">
          <p className="eyebrow mb-3">1 · Motor activo del chat</p>
          <div className="grid sm:grid-cols-2 gap-3">
            <Select value={cloudValue} onValueChange={(v) => { const [provider, model] = v.split("|"); setSel({ provider, model, key_source: choice.key_source === "own" && data.own_keys[provider] ? "own" : "emergent" }); setTest(null); }}>
              <SelectTrigger data-testid="engine-model-select"><SelectValue placeholder="Motor en la nube" /></SelectTrigger>
              <SelectContent>
                {Object.entries(data.catalog).map(([p, c]: any) => c.models.map((m: string) => <SelectItem key={`${p}|${m}`} value={`${p}|${m}`}>{c.label} · {m}</SelectItem>))}
              </SelectContent>
            </Select>
            {choice.provider !== "local" && (
              <Select value={choice.key_source} onValueChange={(v) => { setSel({ ...choice, key_source: v }); setTest(null); }}>
                <SelectTrigger data-testid="engine-key-source-select"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="emergent">Clave universal de Emergent</SelectItem>
                  <SelectItem value="own" disabled={!data.own_keys[choice.provider]}>Mi propia clave{data.own_keys[choice.provider] ? "" : " (no guardada)"}</SelectItem>
                </SelectContent>
              </Select>
            )}
          </div>
          {data.local_models.length > 0 && (
            <div className="flex flex-wrap gap-2 mt-3">
              {data.local_models.map((m: any) => (
                <button key={`${m.device_id}-${m.name}`} onClick={() => { setSel({ provider: "local", model: m.name, server: m.server, device_id: m.device_id }); setTest(null); }} data-testid={`engine-local-${m.name}`}
                  className={`telemetry normal-case tracking-normal ${choice.provider === "local" && choice.model === m.name ? "text-[#090A0C] bg-[#C6F432] border-[#C6F432]" : "text-slate-300 border-[#323F58]"}`}>
                  {m.name} · {m.device_name}
                </button>
              ))}
            </div>
          )}
          <p className="text-xs text-slate-500 mt-3">Pruébalo antes de activarlo. Claude Sonnet 4.6 es el recomendado para manejar la pantalla.</p>
          <div className="flex flex-wrap gap-2 mt-4 items-center">
            <Button variant="outline" disabled={!!busy} data-testid="engine-test-btn"
              onClick={() => wrap("test", async () => { const r = await api.post("/engines/test", choice); setTest(r.data); })}>
              {busy === "test" ? <Loader2 className="h-4 w-4 mr-1 animate-spin" /> : <Zap className="h-4 w-4 mr-1" />}Probar
            </Button>
            <Button className="bg-[#C6F432] text-[#090A0C]" disabled={!!busy || !sel} data-testid="engine-activate-btn"
              onClick={() => wrap("act", async () => { await api.put("/engines/active", choice); toast.success(`Motor activo: ${choice.model}`); setSel(null); reload(); })}>
              <Cpu className="h-4 w-4 mr-1" />Activar
            </Button>
            {test && <span className="font-mono text-xs text-[#C6F432]" data-testid="engine-test-result">Respuesta: «{test.reply}» · {test.ms} ms</span>}
          </div>
        </div>
        <div className="panel p-6 lg:col-span-2" data-testid="engine-keys-card">
          <p className="eyebrow mb-1 flex items-center gap-2"><KeyRound className="h-3.5 w-3.5" />2 · Proveedores por API (tu propia clave)</p>
          <p className="text-xs text-slate-500 mb-4">Opcional. Se guarda cifrada y nunca se muestra. Sin ella se usa la clave universal de Emergent.</p>
          <div className="flex flex-col sm:flex-row gap-2">
            <Select value={keyProv} onValueChange={setKeyProv}>
              <SelectTrigger className="sm:w-48" data-testid="engine-key-provider-select"><SelectValue /></SelectTrigger>
              <SelectContent>{Object.entries(data.catalog).map(([p, c]: any) => <SelectItem key={p} value={p}>{c.label}</SelectItem>)}</SelectContent>
            </Select>
            <Input type="password" value={key} onChange={(e) => setKey(e.target.value)} placeholder="Pega tu API key" autoComplete="off" data-testid="engine-key-input" />
            <Button disabled={!key || !!busy} className="bg-[#C6F432] text-[#090A0C]" data-testid="engine-key-save-btn"
              onClick={() => wrap("key", async () => { await api.put("/engines/keys", { provider: keyProv, api_key: key }); setKey(""); toast.success("Clave guardada"); reload(); })}>Guardar</Button>
          </div>
          <div className="mt-4 space-y-2">
            {Object.entries(data.catalog).map(([p, c]: any) => (
              <div key={p} className="flex items-center justify-between bg-[#141822] rounded-lg px-3 py-2 text-sm" data-testid={`engine-provider-row-${p}`}>
                <span>{c.label}</span>
                <span className="flex items-center gap-3 font-mono text-[11px]">
                  {data.own_keys[p] ? <span className="text-[#C6F432]">Tu clave guardada</span> : <span className="text-slate-500">Clave universal</span>}
                  {data.own_keys[p] && <button aria-label="Quitar clave" data-testid={`engine-key-delete-${p}`} onClick={() => wrap("del", async () => { await api.delete(`/engines/keys/${p}`); reload(); })}><Trash2 className="h-4 w-4 text-slate-500" /></button>}
                </span>
              </div>
            ))}
          </div>
        </div>
        <div className="panel p-6" data-testid="engine-detect-card">
          <p className="eyebrow mb-1 flex items-center gap-2"><Radar className="h-3.5 w-3.5" />3 · Modelos de tus equipos</p>
          <p className="text-xs text-slate-500 mb-4">Busca Ollama o LM Studio abiertos en un PC.</p>
          <Select value={dev} onValueChange={setDev}>
            <SelectTrigger data-testid="engine-detect-device-select"><SelectValue placeholder="Elige un PC encendido" /></SelectTrigger>
            <SelectContent>{(devices || []).filter((d) => d.online).map((d) => <SelectItem key={d.id} value={d.id}>{d.name}</SelectItem>)}</SelectContent>
          </Select>
          <Button variant="outline" className="w-full mt-3" disabled={!dev || !!busy} data-testid="engine-detect-btn"
            onClick={() => wrap("detect", async () => { const r = await api.post("/engines/detect", { device_id: dev }); toast(r.data.models.length ? `${r.data.models.length} modelos encontrados` : "No se encontró Ollama ni LM Studio en ese PC"); reload(); })}>
            {busy === "detect" && <Loader2 className="h-4 w-4 mr-1 animate-spin" />}Detectar modelos
          </Button>
        </div>
      </div>
    </div>
  );
}
