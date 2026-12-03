import React, { useState } from "react";
import { Archive, ArchiveRestore, ChevronDown, ChevronRight, FolderOpen, FolderPlus, MessageSquare, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { errMsg, useApi } from "@/lib/api";

function ThreadBtn({ t, active, onOpen }: any) {
  return (
    <button onClick={() => onOpen(t.id)} data-testid={`thread-item-${t.id}`}
      className={`w-full flex items-center gap-2 text-left text-sm px-3 py-2 rounded-lg ${active ? "bg-[#C6F432]/15 text-[#C6F432]" : "hover:bg-[#141822]"}`}>
      <MessageSquare className="h-4 w-4 shrink-0" /><span className="truncate uppercase">{t.title}</span>
    </button>
  );
}

function Group({ title, icon, count, children, defaultOpen = false, actions, testid }: any) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div className="panel bg-[#0B0D12]" data-testid={testid}>
      <div className="flex items-center gap-2 px-3 py-3">
        <button onClick={() => setOpen(!open)} className="flex items-center gap-2 flex-1 min-w-0 text-left">
          {open ? <ChevronDown className="h-4 w-4 text-slate-500" /> : <ChevronRight className="h-4 w-4 text-slate-500" />}
          {icon}<span className="font-semibold truncate">{title}</span>
        </button>
        <span className="font-mono text-[11px] text-slate-500 bg-[#141822] px-2 py-0.5 rounded">{count}</span>
        {actions}
      </div>
      {open && <div className="px-2 pb-2 space-y-1">{children}</div>}
    </div>
  );
}

export default function ProjectsSheet({ open, onOpenChange, projects, threads, current, onOpen, reload }: any) {
  const api = useApi();
  const [name, setName] = useState("");
  const act = async (fn: () => Promise<any>) => { try { await fn(); reload(); } catch (e) { toast.error(errMsg(e)); } };
  const live = projects.filter((p: any) => !p.archived);
  const archivedP = projects.filter((p: any) => p.archived);
  const loose = threads.filter((t: any) => !t.project_id && !t.archived);
  const archivedT = threads.filter((t: any) => t.archived);
  const pick = (id: string) => { onOpen(id); onOpenChange(false); };
  const projectActions = (p: any) => (
    <span className="flex gap-1">
      <button aria-label={p.archived ? "Desarchivar" : "Archivar"} data-testid={`project-archive-${p.id}`} onClick={() => act(() => api.patch(`/projects/${p.id}`, { archived: !p.archived }))}>
        {p.archived ? <ArchiveRestore className="h-4 w-4 text-slate-400" /> : <Archive className="h-4 w-4 text-slate-400" />}
      </button>
      <button aria-label="Borrar proyecto" data-testid={`project-delete-${p.id}`}
        onClick={() => window.confirm(`¿Borrar «${p.name}» y todos sus hilos?`) && act(() => api.delete(`/projects/${p.id}`))}><Trash2 className="h-4 w-4 text-slate-500 hover:text-[#FF3366]" /></button>
    </span>
  );
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent side="bottom" className="bg-[#0E1117] border-[#222B3D] max-h-[85vh] overflow-auto" data-testid="projects-sheet">
        <SheetHeader><SheetTitle>Proyectos e hilos</SheetTitle><SheetDescription>Abre un proyecto para ver sus conversaciones agrupadas.</SheetDescription></SheetHeader>
        <form className="flex gap-2 my-4" onSubmit={(e) => { e.preventDefault(); if (name.trim()) act(async () => { await api.post("/projects", { name }); setName(""); }); }}>
          <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Nombre del nuevo proyecto" data-testid="project-name-input" />
          <Button type="submit" className="bg-[#C6F432] text-[#090A0C]" data-testid="project-create-btn"><FolderPlus className="h-4 w-4 mr-1" />Crear</Button>
        </form>
        <div className="space-y-3">
          {live.map((p: any) => {
            const ts = threads.filter((t: any) => t.project_id === p.id && !t.archived);
            return (
              <Group key={p.id} title={p.name} icon={<FolderOpen className="h-4 w-4 text-[#C6F432]" />} count={`${ts.length} hilos`} actions={projectActions(p)} testid={`project-group-${p.id}`}>
                {ts.length === 0 && <p className="text-xs text-slate-500 px-3 py-1">Sin hilos. Mueve uno aquí desde la cabecera del hilo.</p>}
                {ts.map((t: any) => <ThreadBtn key={t.id} t={t} active={t.id === current} onOpen={pick} />)}
              </Group>
            );
          })}
          <Group title="Sin proyecto" icon={<FolderOpen className="h-4 w-4 text-slate-400" />} count={`${loose.length} hilos`} defaultOpen testid="project-group-none">
            {loose.map((t: any) => <ThreadBtn key={t.id} t={t} active={t.id === current} onOpen={pick} />)}
          </Group>
          <Group title="Archivados" icon={<Archive className="h-4 w-4 text-slate-400" />} count={`${archivedP.length} proyectos · ${archivedT.length} hilos`} testid="project-group-archived">
            {archivedP.map((p: any) => <div key={p.id} className="flex items-center gap-2 px-3 py-2 text-sm"><FolderOpen className="h-4 w-4" /><span className="flex-1 truncate">{p.name}</span>{projectActions(p)}</div>)}
            {archivedT.map((t: any) => <ThreadBtn key={t.id} t={t} active={t.id === current} onOpen={pick} />)}
          </Group>
        </div>
      </SheetContent>
    </Sheet>
  );
}
