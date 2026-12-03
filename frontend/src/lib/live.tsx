import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { useAuth } from "@clerk/react";
import { toast } from "sonner";
import { BACKEND_URL, useApi } from "./api";

type Handler = (ev: any) => void;
type LiveCtx = {
  connected: boolean;
  stopped: boolean;
  setStopped: (v: boolean) => void;
  confirmations: any[];
  refreshConfirmations: () => void;
  unread: number;
  setUnread: (n: number) => void;
  subscribe: (fn: Handler) => () => void;
};

const Ctx = createContext<LiveCtx | null>(null);
export const useLive = () => useContext(Ctx) as LiveCtx;

export function useLiveEvent(fn: Handler) {
  const { subscribe } = useLive();
  const ref = useRef(fn);
  ref.current = fn;
  useEffect(() => subscribe((ev) => ref.current(ev)), [subscribe]);
}

export function LiveProvider({ children }: { children: React.ReactNode }) {
  const { getToken } = useAuth();
  const api = useApi();
  const subs = useRef(new Set<Handler>());
  const [connected, setConnected] = useState(false);
  const [stopped, setStopped] = useState(false);
  const [confirmations, setConfirmations] = useState<any[]>([]);
  const [unread, setUnread] = useState(0);

  const refreshConfirmations = useCallback(() => {
    api.get("/confirmations").then((r) => setConfirmations(r.data)).catch(() => {});
  }, [api]);

  useEffect(() => {
    api.get("/state").then((r) => setStopped(r.data.stopped)).catch(() => {});
    api.get("/notices").then((r) => setUnread(r.data.filter((n: any) => !n.read).length)).catch(() => {});
    refreshConfirmations();
  }, [api, refreshConfirmations]);

  useEffect(() => {
    let ws: WebSocket | null = null;
    let closed = false;
    let retry: any;
    const connect = async () => {
      const token = await getToken();
      if (!token || closed) return;
      ws = new WebSocket(`${BACKEND_URL.replace(/^http/, "ws")}/api/ws?token=${token}`);
      ws.onopen = () => setConnected(true);
      ws.onclose = () => {
        setConnected(false);
        if (!closed) retry = setTimeout(connect, 3000);
      };
      ws.onmessage = (m) => {
        const ev = JSON.parse(m.data);
        if (ev.type === "notice") {
          setUnread((u) => u + 1);
          const fn = ev.item.level === "error" ? toast.error : ev.item.level === "success" ? toast.success : toast.warning;
          fn(ev.item.title, { description: ev.item.body });
        } else if (ev.type === "confirmation") {
          setConfirmations((c) => [ev.item, ...c]);
        } else if (ev.type === "confirmation_resolved") {
          setConfirmations((c) => c.filter((x) => x.id !== ev.id));
        } else if (ev.type === "state") {
          setStopped(ev.stopped);
        }
        subs.current.forEach((fn) => fn(ev));
      };
    };
    connect();
    return () => {
      closed = true;
      clearTimeout(retry);
      ws?.close();
    };
  }, [getToken]);

  const subscribe = useCallback((fn: Handler) => {
    subs.current.add(fn);
    return () => { subs.current.delete(fn); };
  }, []);

  return (
    <Ctx.Provider value={{ connected, stopped, setStopped, confirmations, refreshConfirmations, unread, setUnread, subscribe }}>
      {children}
    </Ctx.Provider>
  );
}
