import React from "react";
import { ArrowDown, ArrowUp, Plus, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";

export const ACTIONS = ["open_app", "close_app", "list_dir", "copy", "move", "delete", "mkdir", "check_program",
  "run_command", "mouse_click", "type_text", "hotkey", "scroll", "screenshot", "plugin"];
const TYPES: Record<string, string> = { action: "Acción directa", screen: "Manejar pantalla (IA)", wait: "Esperar", check: "Comprobar programa" };

function StepRow({ step, i, total, update, move, remove }: any) {
  const set = (k: string, v: any) => update(i, { ...step, [k]: v });
  return (
    <div className="panel p-4 bg-[#141822]" data-testid={`step-row-${i}`}>
      <div className="flex items-center gap-2 mb-3">
        <span className="font-mono text-xs text-[#C6F432] w-6">{String(i + 1).padStart(2, "0")}</span>
        <Select value={step.type || "action"} onValueChange={(v) => set("type", v)}>
          <SelectTrigger className="w-48 h-9" data-testid={`step-type-select-${i}`}><SelectValue /></SelectTrigger>
          <SelectContent>{Object.entries(TYPES).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}</SelectContent>
        </Select>
        <div className="flex-1" />
        <button disabled={i === 0} onClick={() => move(i, -1)} aria-label="Subir" data-testid={`step-up-btn-${i}`} className="p-1.5 disabled:opacity-30"><ArrowUp className="h-4 w-4" /></button>
        <button disabled={i === total - 1} onClick={() => move(i, 1)} aria-label="Bajar" data-testid={`step-down-btn-${i}`} className="p-1.5 disabled:opacity-30"><ArrowDown className="h-4 w-4" /></button>
        <button onClick={() => remove(i)} aria-label="Quitar paso" data-testid={`step-remove-btn-${i}`} className="p-1.5 text-slate-500 hover:text-[#FF3366]"><Trash2 className="h-4 w-4" /></button>
      </div>
      <Input value={step.description || ""} onChange={(e) => set("description", e.target.value)} placeholder="Descripción del paso" className="mb-2" data-testid={`step-description-input-${i}`} />
      {(step.type || "action") === "action" && (
        <div className="grid sm:grid-cols-3 gap-2">
          <Select value={step.action || ""} onValueChange={(v) => set("action", v)}>
            <SelectTrigger data-testid={`step-action-select-${i}`}><SelectValue placeholder="Acción" /></SelectTrigger>
            <SelectContent>{ACTIONS.map((a) => <SelectItem key={a} value={a}>{a}</SelectItem>)}</SelectContent>
          </Select>
          <Textarea className="sm:col-span-2 font-mono text-xs min-h-[38px]" value={JSON.stringify(step.params || {})} data-testid={`step-params-input-${i}`}
            onChange={(e) => { try { set("params", JSON.parse(e.target.value)); } catch { /* keeps last valid JSON */ } }} />
        </div>
      )}
      {step.type === "screen" && <Textarea value={step.goal || ""} onChange={(e) => set("goal", e.target.value)} placeholder="Objetivo visual, p. ej. «Pulsar Importar en Lightroom»" data-testid={`step-goal-input-${i}`} />}
      {step.type === "wait" && <Input type="number" value={step.seconds || 1} onChange={(e) => set("seconds", Number(e.target.value))} className="w-32" data-testid={`step-seconds-input-${i}`} />}
      {step.type === "check" && <Input value={step.program || ""} onChange={(e) => set("program", e.target.value)} placeholder="lightroom" data-testid={`step-program-input-${i}`} />}
      {(step.notes || []).length > 0 && <p className="text-xs text-[#FFB800] mt-2">Correcciones: {step.notes.join(" · ")}</p>}
    </div>
  );
}

export default function StepsEditor({ steps, onChange }: { steps: any[]; onChange: (s: any[]) => void }) {
  const update = (i: number, s: any) => onChange(steps.map((x, j) => (j === i ? s : x)));
  const move = (i: number, d: number) => {
    const n = [...steps];
    [n[i], n[i + d]] = [n[i + d], n[i]];
    onChange(n);
  };
  const remove = (i: number) => onChange(steps.filter((_, j) => j !== i));
  return (
    <div className="space-y-3" data-testid="steps-editor">
      {steps.map((s, i) => <StepRow key={s.id || i} step={s} i={i} total={steps.length} update={update} move={move} remove={remove} />)}
      <Button variant="outline" onClick={() => onChange([...steps, { type: "action", action: "open_app", params: { target: "" }, description: "" }])} data-testid="step-add-btn">
        <Plus className="h-4 w-4 mr-1" />Añadir paso
      </Button>
      <p className="text-xs text-slate-500">Usa <code className="text-[#C6F432]">{"{{clave}}"}</code> en parámetros u objetivos para los datos que cambian cada vez.</p>
    </div>
  );
}
