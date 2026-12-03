import React, { useEffect, useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { UserButton } from "@clerk/react";
import {
  Activity, ArrowLeftRight, Bell, Bot, BrainCircuit, CalendarClock, Cpu, GraduationCap, KeyRound, LayoutGrid, Link2, Menu, MonitorSmartphone, Sparkles, Speaker,
} from "lucide-react";
import { Sheet, SheetContent, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { useLive } from "@/lib/live";
import StopButton from "./StopButton";
import ConfirmationsDock from "./ConfirmationsDock";
import NoticesBell from "./NoticesBell";
import WakeWord from "./WakeWord";

export const NAV = [
  { to: "/", label: "Centro de mando", icon: LayoutGrid, id: "dashboard" },
  { to: "/chat", label: "Agente", icon: Bot, id: "agent-chat" },
  { to: "/dispositivos", label: "Dispositivos", icon: MonitorSmartphone, id: "devices" },
  { to: "/habilidades", label: "Habilidades", icon: Sparkles, id: "skills-library" },
  { to: "/ensenar", label: "Enseñar", icon: GraduationCap, id: "teach-mode" },
  { to: "/motores", label: "Motores IA", icon: BrainCircuit, id: "engines" },
  { to: "/archivos", label: "Transferencias", icon: ArrowLeftRight, id: "files" },
  { to: "/tareas", label: "Tareas programadas", icon: CalendarClock, id: "schedules" },
  { to: "/actividad", label: "Seguridad y registro", icon: Activity, id: "security-logs" },
  { to: "/credenciales", label: "Credenciales", icon: KeyRound, id: "credentials" },
  { to: "/conexiones", label: "Enlaces externos", icon: Link2, id: "connections" },
  { to: "/alexa", label: "Alexa", icon: Speaker, id: "alexa" },
];
const DOCK = [NAV[0], NAV[1], NAV[2], NAV[3]];

const linkCls = ({ isActive }: { isActive: boolean }) =>
  `flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm transition-colors duration-150 ${
    isActive ? "bg-[#C6F432]/10 text-[#C6F432] border border-[#C6F432]/30" : "text-slate-400 hover:text-white hover:bg-[#141822] border border-transparent"}`;

function Brand() {
  return (
    <div className="flex items-center gap-2.5">
      <div className="h-8 w-8 rounded-lg bg-[#C6F432] grid place-items-center"><Cpu className="h-4 w-4 text-[#090A0C]" /></div>
      <span className="font-display font-black tracking-tight whitespace-nowrap">KRAI <span className="text-slate-500 font-normal hidden sm:inline">CENTRAL</span></span>
    </div>
  );
}

export default function Layout() {
  const { connected } = useLive();
  const [more, setMore] = useState(false);
  const [wakeV, setWakeV] = useState(0);
  useEffect(() => {
    const f = () => setWakeV((v) => v + 1);
    window.addEventListener("krai-wake-config", f);
    return () => window.removeEventListener("krai-wake-config", f);
  }, []);
  const navigate = useNavigate();
  return (
    <div className="min-h-screen flex">
      <aside className="hidden lg:flex w-64 shrink-0 flex-col border-r border-[#222B3D] bg-[#090A0C] p-4 sticky top-0 h-screen">
        <div className="px-2 py-2 mb-6"><Brand /></div>
        <nav className="space-y-1 flex-1">
          {NAV.map((n) => (
            <NavLink key={n.to} to={n.to} end={n.to === "/"} className={linkCls} data-testid={`nav-${n.id}-link`}>
              <n.icon className="h-4 w-4" />{n.label}
            </NavLink>
          ))}
        </nav>
        <div className="flex items-center gap-2 px-2 font-mono text-[11px] text-slate-500" data-testid="live-connection-status">
          <span className={`h-2 w-2 rounded-full ${connected ? "bg-[#10B981] pulse-dot text-[#10B981]" : "bg-slate-600"}`} />
          {connected ? "Tiempo real activo" : "Reconectando…"}
        </div>
      </aside>

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="sticky top-0 z-30 h-16 border-b border-[#222B3D] bg-[#0E1117]/90 backdrop-blur-xl flex items-center gap-3 px-4 sm:px-6">
          <div className="lg:hidden"><Brand /></div>
          <div className="flex-1" />
          <NoticesBell />
          <StopButton />
          <UserButton />
        </header>
        <main className="flex-1 p-4 sm:p-6 lg:p-8 pb-28 lg:pb-8 max-w-[1500px] w-full">
          <Outlet />
        </main>
      </div>

      <nav className="lg:hidden fixed bottom-0 inset-x-0 z-40 border-t border-[#222B3D] bg-[#0E1117]/95 backdrop-blur-xl grid grid-cols-5 h-[68px]" data-testid="mobile-dock">
        {DOCK.map((n) => (
          <NavLink key={n.to} to={n.to} end={n.to === "/"} data-testid={`dock-${n.id}-link`}
            className={({ isActive }) => `flex flex-col items-center justify-center gap-1 text-[10px] ${isActive ? "text-[#C6F432]" : "text-slate-400"}`}>
            <n.icon className="h-5 w-5" />{n.label.split(" ")[0]}
          </NavLink>
        ))}
        <button onClick={() => setMore(true)} className="flex flex-col items-center justify-center gap-1 text-[10px] text-slate-400" data-testid="dock-more-btn">
          <Menu className="h-5 w-5" />Más
        </button>
      </nav>
      <Sheet open={more} onOpenChange={setMore}>
        <SheetContent side="bottom" className="bg-[#0E1117] border-[#222B3D]">
          <SheetHeader><SheetTitle>Más opciones</SheetTitle></SheetHeader>
          <div className="grid grid-cols-2 gap-2 mt-4">
            {NAV.slice(4).map((n) => (
              <button key={n.to} onClick={() => { setMore(false); navigate(n.to); }} data-testid={`more-${n.id}-link`}
                className="panel p-4 flex items-center gap-3 text-sm"><n.icon className="h-4 w-4 text-[#C6F432]" />{n.label}</button>
            ))}
          </div>
        </SheetContent>
      </Sheet>
      <ConfirmationsDock />
      <WakeWord key={wakeV} />
    </div>
  );
}

export function PageHeader({ eyebrow, title, children }: { eyebrow: string; title: string; children?: React.ReactNode }) {
  return (
    <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 mb-8 fade-up">
      <div>
        <p className="eyebrow mb-2">{eyebrow}</p>
        <h1 className="text-3xl sm:text-4xl lg:text-5xl font-black tracking-tight uppercase">{title}</h1>
      </div>
      {children && <div className="flex flex-wrap gap-2">{children}</div>}
    </div>
  );
}

export { Bell };
