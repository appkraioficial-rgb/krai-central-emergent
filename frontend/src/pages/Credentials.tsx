import React, { useState } from "react";
import { KeyRound, Pencil, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { PageHeader } from "@/components/Layout";
import { Empty } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { errMsg, fmtDate, useApi, useFetch } from "@/lib/api";

const EMPTY = { name: "", site: "", username: "", password: "", notes: "" };

export default function Credentials() {
  const api = useApi();
  const { data, reload } = useFetch<any[]>("/credentials");
  const [edit, setEdit] = useState<any>(null);
  const save = async () => {
    try {
      edit.id ? await api.put(`/credentials/${edit.id}`, edit) : await api.post("/credentials", edit);
      toast.success("Credencial guardada");
      setEdit(null);
      reload();
    } catch (e) { toast.error(errMsg(e)); }
  };
  return (
    <div>
      <PageHeader eyebrow="Enlaces externos · cifradas" title="Credenciales">
        <Button onClick={() => setEdit({ ...EMPTY })} className="bg-[#C6F432] text-[#090A0C]" data-testid="credential-new-btn"><Plus className="h-4 w-4 mr-1" />Nueva</Button>
      </PageHeader>
      <p className="text-sm text-slate-400 -mt-4 mb-6 max-w-2xl">Las contraseñas se guardan cifradas y nunca se muestran. El agente solo puede escribirlas en un PC después de que apruebes cada uso.</p>
      {data && data.length === 0 && <Empty title="Sin credenciales">Guarda los accesos que el agente necesite para iniciar sesión en tus programas o webs.</Empty>}
      <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-4">
        {(data || []).map((c) => (
          <div key={c.id} className="panel p-5" data-testid={`credential-card-${c.id}`}>
            <div className="flex justify-between gap-2">
              <h3 className="font-display font-bold flex items-center gap-2"><KeyRound className="h-4 w-4 text-[#C6F432]" />{c.name}</h3>
              <div className="flex gap-2">
                <button aria-label="Editar" data-testid={`credential-edit-${c.id}`} onClick={() => setEdit({ ...c, password: "" })}><Pencil className="h-4 w-4 text-slate-400" /></button>
                <button aria-label="Borrar" data-testid={`credential-delete-${c.id}`} onClick={async () => { await api.delete(`/credentials/${c.id}`); reload(); }}><Trash2 className="h-4 w-4 text-slate-500 hover:text-[#FF3366]" /></button>
              </div>
            </div>
            <p className="text-sm text-slate-400 mt-2 truncate">{c.site || "—"}</p>
            <p className="font-mono text-xs mt-2">{c.username || "sin usuario"} · {c.has_password ? "••••••••" : "sin contraseña"}</p>
            <p className="font-mono text-[10px] text-slate-500 mt-2">Último uso: {fmtDate(c.last_used_at)}</p>
          </div>
        ))}
      </div>
      <Dialog open={!!edit} onOpenChange={(o) => !o && setEdit(null)}>
        <DialogContent className="bg-[#0E1117] border-[#222B3D]">
          <DialogHeader><DialogTitle>{edit?.id ? "Editar credencial" : "Nueva credencial"}</DialogTitle></DialogHeader>
          {edit && (["name", "site", "username", "password", "notes"] as const).map((k) => (
            <Input key={k} type={k === "password" ? "password" : "text"} value={edit[k] || ""} onChange={(e) => setEdit({ ...edit, [k]: e.target.value })} data-testid={`credential-${k}-input`}
              placeholder={{ name: "Nombre, p. ej. Adobe", site: "Web o programa", username: "Usuario o email", password: edit.id ? "Nueva contraseña (vacío = no cambiar)" : "Contraseña", notes: "Notas" }[k]} autoComplete="off" />
          ))}
          <DialogFooter><Button onClick={save} disabled={!edit?.name} className="bg-[#C6F432] text-[#090A0C]" data-testid="credential-save-btn">Guardar</Button></DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
