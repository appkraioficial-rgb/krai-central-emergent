import React, { useState } from "react";
import { Bell } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { fmtDate, useApi } from "@/lib/api";
import { useLive } from "@/lib/live";

const DOT: Record<string, string> = { error: "bg-[#FF3366]", success: "bg-[#C6F432]", warning: "bg-[#FFB800]", info: "bg-[#00E5FF]" };

export default function NoticesBell() {
  const api = useApi();
  const { unread, setUnread } = useLive();
  const [items, setItems] = useState<any[]>([]);
  const navigate = useNavigate();
  const open = async (o: boolean) => {
    if (!o) return;
    const r = await api.get("/notices");
    setItems(r.data);
    await api.post("/notices/read-all");
    setUnread(0);
  };
  return (
    <Popover onOpenChange={open}>
      <PopoverTrigger asChild>
        <button className="relative h-10 w-10 grid place-items-center rounded-lg border border-[#222B3D] hover:border-[#323F58]" data-testid="notices-bell-btn" aria-label="Avisos">
          <Bell className="h-4 w-4" />
          {unread > 0 && <span className="absolute -top-1 -right-1 min-w-5 h-5 px-1 rounded-full bg-[#FF3366] text-[10px] font-bold grid place-items-center" data-testid="notices-unread-count">{unread}</span>}
        </button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-[340px] bg-[#0E1117] border-[#222B3D] p-0">
        <div className="px-4 py-3 border-b border-[#222B3D] eyebrow">Avisos</div>
        <div className="max-h-96 overflow-auto" data-testid="notices-list">
          {items.length === 0 && <p className="p-4 text-sm text-slate-500">Sin avisos por ahora.</p>}
          {items.map((n) => (
            <button key={n.id} onClick={() => n.link && navigate(n.link)} className="w-full text-left px-4 py-3 border-b border-[#1B2232] hover:bg-[#141822] flex gap-3">
              <span className={`mt-1.5 h-2 w-2 rounded-full shrink-0 ${DOT[n.level] || DOT.info}`} />
              <span className="min-w-0">
                <span className="block text-sm font-medium">{n.title}</span>
                {n.body && <span className="block text-xs text-slate-400 truncate">{n.body}</span>}
                <span className="block font-mono text-[10px] text-slate-500 mt-1">{fmtDate(n.at)}</span>
              </span>
            </button>
          ))}
        </div>
      </PopoverContent>
    </Popover>
  );
}
