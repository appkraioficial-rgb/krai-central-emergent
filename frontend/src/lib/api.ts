import axios, { AxiosInstance } from "axios";
import { useAuth } from "@clerk/react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

export const BACKEND_URL = process.env.REACT_APP_BACKEND_URL as string;
export const API = `${BACKEND_URL}/api`;

export function useApi(): AxiosInstance {
  const { getToken } = useAuth();
  const ref = useRef(getToken);
  ref.current = getToken;
  return useMemo(() => {
    const inst = axios.create({ baseURL: API });
    inst.interceptors.request.use(async (cfg) => {
      const t = await ref.current();
      if (t) cfg.headers.Authorization = `Bearer ${t}`;
      return cfg;
    });
    return inst;
  }, []);
}

export const errMsg = (e: any): string => e?.response?.data?.detail || e?.message || "Error";

export function useFetch<T = any>(path: string | null, deps: any[] = []) {
  const api = useApi();
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const reload = useCallback(async () => {
    if (!path) return;
    try {
      const r = await api.get(path);
      setData(r.data);
      setError(null);
    } catch (e) {
      setError(errMsg(e));
    } finally {
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [api, path, ...deps]);
  useEffect(() => { reload(); }, [reload]);
  return { data, setData, loading, error, reload };
}

export const reqId = () => (crypto as any).randomUUID?.() || `${Date.now()}-${Math.random()}`;

export function fmtDate(s?: string | null) {
  if (!s) return "—";
  return new Date(s).toLocaleString("es-ES", { dateStyle: "short", timeStyle: "short" });
}

export function fmtSize(n?: number | null) {
  if (n == null) return "";
  if (n < 1024) return `${n} B`;
  if (n < 1048576) return `${(n / 1024).toFixed(1)} KB`;
  if (n < 1073741824) return `${(n / 1048576).toFixed(1)} MB`;
  return `${(n / 1073741824).toFixed(2)} GB`;
}

export const STATUS_LABEL: Record<string, string> = {
  running: "En marcha", done: "Completada", failed: "Fallida", cancelled: "Cancelada", paused: "En pausa",
  needs_help: "Necesita ayuda", missed: "Perdida", pending: "Pendiente", sending: "Enviando", starting: "Iniciando",
};

export const STATUS_COLOR: Record<string, string> = {
  running: "text-[#00E5FF] border-[#00E5FF]/40", done: "text-[#C6F432] border-[#C6F432]/40",
  failed: "text-[#FF3366] border-[#FF3366]/40", cancelled: "text-slate-400 border-slate-600",
  paused: "text-[#FFB800] border-[#FFB800]/40", needs_help: "text-[#FFB800] border-[#FFB800]/40",
  missed: "text-[#FF3366] border-[#FF3366]/40", pending: "text-slate-300 border-slate-600",
  sending: "text-[#00E5FF] border-[#00E5FF]/40", starting: "text-[#00E5FF] border-[#00E5FF]/40",
};
