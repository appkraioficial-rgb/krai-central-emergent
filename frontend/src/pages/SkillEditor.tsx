import React, { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { History, Loader2, Play, Plus, Save, Trash2, X } from "lucide-react";
import { toast } from "sonner";
import { PageHeader } from "@/components/Layout";
import StepsEditor from "@/components/StepsEditor";
import { StatusBadge } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter,
  AlertDialogHeader, AlertDialogTitle, AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { errMsg, fmtDate, useApi, useFetch } from "@/lib/api";

function ListEditor({ items, onChange, placeholder, testid }: { items: string[]; onChange: (v: string[]) => void; placeholder: string; testid: string }) {
  const [v, setV] = useState("");
  return (
    <div>
      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (v.trim()) { onChange([...items, v.trim()]); setV(""); } }}>
        <Input value={v} onChange={(e) => setV(e.target.value)} placeholder={placeholder} data-testid={`${testid}-input`} />
        <Button type="submit" variant="outline" size="icon" aria-label="Añadir" data-testid={`${testid}-add-btn`}><Plus className="h-4 w-4" /></Button>
      </form>
      <div className="flex flex-wrap gap-2 mt-3">
        {items.map((x, i) => (
          <span key={i} className="telemetry text-slate-200 border-[#323F58] flex items-center gap-1 normal-case tracking-normal">{x}
            <button onClick={() => onChange(items.filter((_, j) => j !== i))} aria-label="Quitar"><X className="h-3 w-3" /></button></span>
        ))}
      </div>
    </div>
  );
}

function RunDialog({ skill, open, onClose }: any) {
  const api = useApi();
  const navigate = useNavigate();
  const { data: devices } = useFetch<any[]>("/devices");
  const [dev, setDev] = useState("");
  const [vars, setVars] = useState<any>({});
  const [busy, setBusy] = useState(false);
  useEffect(() => { setVars(Object.fromEntries((skill.variables || []).map((v: any) => [v.key, (skill.device_overrides?.[dev] || {})[v.key] ?? v.default ?? ""]))); }, [skill, dev]);
  const run = async () => {
    setBusy(true);
    try { const r = await api.post(`/skills/${skill.id}/run`, { device_id: dev, variables: vars }); navigate(`/ejecuciones/${r.data.id}`); }
    catch (e) { toast.error(errMsg(e)); } finally { setBusy(false); }
  };
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="bg-[#0E1117] border-[#222B3D]">
        <DialogHeader><DialogTitle>Ejecutar «{skill.name}»</DialogTitle></DialogHeader>
        <Select value={dev} onValueChange={setDev}>
          <SelectTrigger data-testid="run-device-select"><SelectValue placeholder="Elige un PC" /></SelectTrigger>
          <SelectContent>{(devices || []).filter((d) => !d.revoked).map((d) => <SelectItem key={d.id} value={d.id} disabled={!d.online}>{d.name}{d.online ? "" : " (apagado)"}</SelectItem>)}</SelectContent>
        </Select>
        {(skill.variables || []).map((v: any) => (
          <label key={v.key} className="block text-sm"><span className="eyebrow">{v.label || v.key}</span>
            <Input value={vars[v.key] ?? ""} onChange={(e) => setVars({ ...vars, [v.key]: e.target.value })} className="mt-1" data-testid={`run-var-input-${v.key}`} /></label>
        ))}
        <DialogFooter><Button onClick={run} disabled={!dev || busy} className="bg-[#C6F432] text-[#090A0C]" data-testid="run-start-btn">{busy && <Loader2 className="h-4 w-4 mr-2 animate-spin" />}Ejecutar</Button></DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

export default function SkillEditor() {
  const { id } = useParams();
  const api = useApi();
  const navigate = useNavigate();
  const { data, setData } = useFetch<any>(`/skills/${id}`);
  const { data: versions, reload: reloadVersions } = useFetch<any[]>(`/skills/${id}/versions`);
  const { data: runs } = useFetch<any[]>(`/runs?skill_id=${id}`);
  const { data: devices } = useFetch<any[]>("/devices");
  const [s, setS] = useState<any>(null);
  const [note, setNote] = useState("");
  const [corr, setCorr] = useState("");
  const [running, setRunning] = useState(false);
  const apply = (d: any) => { setData(d); setS(JSON.parse(JSON.stringify(d))); };
  useEffect(() => { if (data && (!s || s.id !== data.id)) setS(JSON.parse(JSON.stringify(data))); }, [data, s]);
  if (!s) return null;
  const set = (k: string, v: any) => setS({ ...s, [k]: v });
  const save = async () => {
    try { const r = await api.put(`/skills/${id}`, { ...s, note }); apply(r.data); setNote(""); reloadVersions(); toast.success(`Guardada como v${r.data.version}`); }
    catch (e) { toast.error(errMsg(e)); }
  };
  const restore = async (v: number) => {
    try { const r = await api.post(`/skills/${id}/restore/${v}`); apply(r.data); reloadVersions(); toast.success(`Restaurada la v${v}`); } catch (e) { toast.error(errMsg(e)); }
  };
  const addCorrection = async () => {
    if (!corr.trim()) return;
    await api.post(`/skills/${id}/corrections`, { text: corr });
    setCorr("");
    const r = await api.get(`/skills/${id}`);
    setData(r.data);
    setS({ ...s, corrections: r.data.corrections, steps: r.data.steps });
    toast.success("Corrección guardada");
  };
  const perms = s.permissions || { folders: [], programs: [] };
  return (
    <div>
      <PageHeader eyebrow={`Habilidad · v${s.version}`} title={s.name}>
        <Button onClick={() => setRunning(true)} className="bg-[#00E5FF] text-[#090A0C] hover:bg-[#00C8E0]" data-testid="skill-run-btn"><Play className="h-4 w-4 mr-1" />Ejecutar</Button>
        <Button onClick={save} className="bg-[#C6F432] text-[#090A0C]" data-testid="skill-save-version-btn"><Save className="h-4 w-4 mr-1" />Guardar versión</Button>
        <AlertDialog>
          <AlertDialogTrigger asChild><Button variant="outline" size="icon" aria-label="Borrar habilidad" data-testid="skill-delete-btn"><Trash2 className="h-4 w-4" /></Button></AlertDialogTrigger>
          <AlertDialogContent className="bg-[#0E1117] border-[#222B3D]">
            <AlertDialogHeader><AlertDialogTitle>¿Borrar «{s.name}»?</AlertDialogTitle>
              <AlertDialogDescription>Se borra con todas sus versiones y se pausan sus tareas programadas.</AlertDialogDescription></AlertDialogHeader>
            <AlertDialogFooter><AlertDialogCancel>Cancelar</AlertDialogCancel>
              <AlertDialogAction className="bg-[#FF3366]" data-testid="skill-delete-confirm-btn" onClick={async () => { await api.delete(`/skills/${id}`); navigate("/habilidades"); }}>Borrar</AlertDialogAction></AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      </PageHeader>
      <div className="grid lg:grid-cols-3 gap-4 mb-4">
        <Input value={s.name} onChange={(e) => set("name", e.target.value)} placeholder="Nombre" data-testid="skill-name-input" />
        <Input value={s.description || ""} onChange={(e) => set("description", e.target.value)} placeholder="Descripción" className="lg:col-span-2" data-testid="skill-description-input" />
      </div>
      <Input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Nota de esta versión (opcional)" className="mb-6 max-w-md" data-testid="skill-version-note-input" />
      <Tabs defaultValue="steps">
        <TabsList className="bg-[#0E1117] border border-[#222B3D] mb-4 flex-wrap h-auto">
          {[["steps", "Pasos"], ["vars", "Variables"], ["perms", "Permisos"], ["pc", "Por PC"], ["fix", "Correcciones"], ["versions", "Versiones"], ["runs", "Historial"]].map(([k, l]) =>
            <TabsTrigger key={k} value={k} data-testid={`skill-tab-${k}`}>{l}</TabsTrigger>)}
        </TabsList>
        <TabsContent value="steps"><StepsEditor steps={s.steps || []} onChange={(v) => set("steps", v)} /></TabsContent>
        <TabsContent value="vars">
          <div className="panel p-5 space-y-3">
            {(s.variables || []).map((v: any, i: number) => (
              <div key={i} className="grid sm:grid-cols-[1fr_1fr_1fr_auto] gap-2">
                {["key", "label", "default"].map((k) => (
                  <Input key={k} value={v[k] || ""} placeholder={{ key: "clave", label: "Etiqueta", default: "Valor por defecto" }[k]} data-testid={`var-${k}-input-${i}`}
                    onChange={(e) => set("variables", s.variables.map((x: any, j: number) => (j === i ? { ...x, [k]: e.target.value } : x)))} />
                ))}
                <Button variant="outline" size="icon" aria-label="Quitar" onClick={() => set("variables", s.variables.filter((_: any, j: number) => j !== i))}><Trash2 className="h-4 w-4" /></Button>
              </div>
            ))}
            <Button variant="outline" onClick={() => set("variables", [...(s.variables || []), { key: "", label: "", default: "" }])} data-testid="var-add-btn"><Plus className="h-4 w-4 mr-1" />Añadir variable</Button>
          </div>
        </TabsContent>
        <TabsContent value="perms">
          <div className="grid lg:grid-cols-3 gap-4">
            <div className="panel p-5"><p className="eyebrow mb-1">Carpetas aprobadas</p><p className="text-xs text-slate-500 mb-3">Solo puede tocar archivos dentro de estas carpetas.</p>
              <ListEditor items={perms.folders || []} onChange={(v) => set("permissions", { ...perms, folders: v })} placeholder="C:\Users\yo\Fotos" testid="perm-folder" /></div>
            <div className="panel p-5"><p className="eyebrow mb-1">Programas aprobados</p><p className="text-xs text-slate-500 mb-3">Solo puede abrir, cerrar o usar plugins de estos.</p>
              <ListEditor items={perms.programs || []} onChange={(v) => set("permissions", { ...perms, programs: v })} placeholder="lightroom" testid="perm-program" /></div>
            <div className="panel p-5"><p className="eyebrow mb-1">Programas necesarios</p><p className="text-xs text-slate-500 mb-3">Se comprueba que estén instalados antes de empezar.</p>
              <ListEditor items={s.requires || []} onChange={(v) => set("requires", v)} placeholder="lightroom" testid="require-program" /></div>
            <div className="panel p-5 lg:col-span-3 grid sm:grid-cols-2 gap-4">
              <label className="text-sm"><span className="eyebrow">Límite de pasos</span><Input type="number" className="mt-1" value={s.limits?.max_steps ?? 60} data-testid="limit-steps-input" onChange={(e) => set("limits", { ...s.limits, max_steps: Number(e.target.value) })} /></label>
              <label className="text-sm"><span className="eyebrow">Límite de minutos</span><Input type="number" className="mt-1" value={s.limits?.max_minutes ?? 20} data-testid="limit-minutes-input" onChange={(e) => set("limits", { ...s.limits, max_minutes: Number(e.target.value) })} /></label>
            </div>
          </div>
        </TabsContent>
        <TabsContent value="pc">
          <div className="space-y-4">
            <p className="text-sm text-slate-400">Rutas y datos propios de cada PC. Si un campo está vacío se usa el valor por defecto.</p>
            {(devices || []).filter((d) => !d.revoked).map((d) => (
              <div key={d.id} className="panel p-5" data-testid={`override-device-${d.id}`}>
                <p className="font-semibold mb-3">{d.name}</p>
                <div className="grid sm:grid-cols-2 gap-3">
                  {(s.variables || []).map((v: any) => (
                    <label key={v.key} className="text-sm"><span className="eyebrow">{v.label || v.key}</span>
                      <Input className="mt-1" placeholder={v.default} value={s.device_overrides?.[d.id]?.[v.key] || ""} data-testid={`override-input-${d.id}-${v.key}`}
                        onChange={(e) => {
                          const cur = { ...(s.device_overrides?.[d.id] || {}), [v.key]: e.target.value };
                          if (!e.target.value) delete cur[v.key];
                          set("device_overrides", { ...(s.device_overrides || {}), [d.id]: cur });
                        }} /></label>
                  ))}
                  {(s.variables || []).length === 0 && <p className="text-xs text-slate-500">Esta habilidad no tiene variables.</p>}
                </div>
              </div>
            ))}
          </div>
        </TabsContent>
        <TabsContent value="fix">
          <div className="panel p-5">
            <p className="text-sm text-slate-400 mb-3">Cuando se equivoque, explícale qué debía hacer. La corrección queda guardada y la usa en las próximas ejecuciones.</p>
            <div className="flex gap-2"><Textarea value={corr} onChange={(e) => setCorr(e.target.value)} placeholder="Ej.: el botón Exportar está en el menú Archivo, no en la barra" data-testid="correction-input" />
              <Button onClick={addCorrection} className="bg-[#C6F432] text-[#090A0C]" data-testid="correction-add-btn">Guardar</Button></div>
            <ul className="mt-4 space-y-2">{(s.corrections || []).slice().reverse().map((c: any) => <li key={c.id} className="bg-[#141822] rounded p-3 text-sm">{c.text}<span className="block font-mono text-[10px] text-slate-500 mt-1">{fmtDate(c.at)}</span></li>)}</ul>
          </div>
        </TabsContent>
        <TabsContent value="versions">
          <div className="panel divide-y divide-[#1B2232]" data-testid="versions-list">
            {(versions || []).map((v) => (
              <div key={v.id} className="flex items-center justify-between p-4 gap-3">
                <div><span className="font-mono text-[#00E5FF]">v{v.version}</span> <span className="text-sm text-slate-300 ml-2">{v.note}</span><span className="block font-mono text-[10px] text-slate-500">{fmtDate(v.at)}</span></div>
                {v.version !== s.version && <Button variant="outline" size="sm" onClick={() => restore(v.version)} data-testid={`version-restore-btn-${v.version}`}><History className="h-4 w-4 mr-1" />Volver a esta</Button>}
              </div>
            ))}
          </div>
        </TabsContent>
        <TabsContent value="runs">
          <div className="panel divide-y divide-[#1B2232]">
            {(runs || []).length === 0 && <p className="p-4 text-sm text-slate-500">Aún no se ha ejecutado.</p>}
            {(runs || []).map((r) => (
              <Link key={r.id} to={`/ejecuciones/${r.id}`} className="flex justify-between items-center p-4 hover:bg-[#141822]">
                <span className="text-sm">{r.device_name} · v{r.skill_version} · <span className="font-mono text-xs text-slate-500">{fmtDate(r.started_at)}</span></span><StatusBadge status={r.status} />
              </Link>
            ))}
          </div>
        </TabsContent>
      </Tabs>
      <RunDialog skill={data} open={running} onClose={() => setRunning(false)} />
    </div>
  );
}
