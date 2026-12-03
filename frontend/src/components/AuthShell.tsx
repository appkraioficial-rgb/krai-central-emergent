import React from "react";
import { Cpu } from "lucide-react";

export default function AuthShell({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen grid lg:grid-cols-2">
      <div className="hidden lg:flex flex-col justify-between p-12 border-r border-[#222B3D] bg-[#07080A] relative overflow-hidden">
        <div className="flex items-center gap-3">
          <div className="h-9 w-9 rounded-lg bg-[#C6F432] grid place-items-center"><Cpu className="h-5 w-5 text-[#090A0C]" /></div>
          <span className="font-display font-black tracking-tight text-xl">KRAI CENTRAL</span>
        </div>
        <div className="max-w-md fade-up">
          <p className="eyebrow mb-4">Un agente · todos tus PCs</p>
          <h1 className="text-5xl font-black uppercase leading-[0.95] tracking-tight">Enséñale una vez.<br /><span className="text-[#C6F432]">Lo hace siempre.</span></h1>
          <p className="mt-6 text-slate-400 leading-relaxed">Graba una tarea, explícala con tu voz y tu agente la repetirá en cualquiera de tus PCs, cuando se lo pidas o a la hora que elijas.</p>
        </div>
        <p className="font-mono text-xs text-slate-500">Confirmación antes de borrar, instalar o ejecutar · Parada instantánea</p>
        <div className="absolute -right-24 -bottom-24 h-96 w-96 rounded-full bg-[#C6F432]/10 blur-3xl" />
      </div>
      <div className="flex items-center justify-center p-4 min-h-screen">{children}</div>
    </div>
  );
}
