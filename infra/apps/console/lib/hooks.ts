"use client";

import { useEffect, useReducer, useRef, useState } from "react";
import { api } from "./api";

/* ── generic fetch hook ─────────────────────────────────────────────────── */
interface State<T> { data: T | null; loading: boolean; error: string | null }
type Action<T> = { type: "ok"; data: T } | { type: "err"; msg: string } | { type: "load" };

function reducer<T>(s: State<T>, a: Action<T>): State<T> {
  if (a.type === "load") return { ...s, loading: true, error: null };
  if (a.type === "ok")   return { data: a.data, loading: false, error: null };
  return { ...s, loading: false, error: a.msg };
}

function useFetch<T>(path: string, deps: unknown[] = []) {
  const [state, dispatch] = useReducer(reducer<T>, { data: null, loading: true, error: null });
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    dispatch({ type: "load" });
    api<T>(path)
      .then(d => { if (mounted.current) dispatch({ type: "ok", data: d }); })
      .catch((e: unknown) => { if (mounted.current) dispatch({ type: "err", msg: String(e) }); });
    return () => { mounted.current = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, ...deps]);
  return state;
}

/* ── Stats (/api/stats/) ─────────────────────────────────────────────────── */
export interface Stats {
  by_status: Record<string, number>;
  today: {
    opened: number;
    resolved: number;
    resolved_by_bot: number;
    escalated: number;
    avg_wait_seconds: number | null;
    csat_avg: number | null;
  };
  agents_online: number;
}

export function useStats() {
  return useFetch<Stats>("/api/stats/");
}

/* ── Conversations (/api/conversations/) ─────────────────────────────────── */
export interface ConvItem {
  id: number;
  status: string;
  customer: { name: string; email: string; channel?: string } | null;
  assigned_agent: { id: number; name: string } | null;
  created_at: string;
  last_message_at: string | null;
  channel?: string;
}

export function useConversations(statusFilter?: string) {
  const path = statusFilter ? `/api/conversations/?status=${statusFilter}` : "/api/conversations/";
  return useFetch<ConvItem[]>(path, [statusFilter]);
}

/* ── Agents (/api/agents/) ───────────────────────────────────────────────── */
export interface AgentItem {
  id: number;
  name: string;
  status: string;
  level: string;
}

export function useAgents() {
  return useFetch<AgentItem[]>("/api/agents/");
}

/* ── Channels (/api/v1/channels/) ───────────────────────────────────────── */
export interface ChannelItem {
  id: number;
  name: string;
  kind: string;
  is_active: boolean;
  created_at?: string;
}

export function useChannels() {
  return useFetch<{ results?: ChannelItem[]; count?: number } | ChannelItem[]>("/api/v1/channels/");
}

/* ── Integrations (/api/v1/integrations/) ───────────────────────────────── */
export interface IntegrationItem {
  id: number;
  name: string;
  kind?: string;
  is_active: boolean;
  created_at?: string;
}

export function useIntegrations() {
  return useFetch<{ results?: IntegrationItem[]; count?: number } | IntegrationItem[]>("/api/v1/integrations/");
}

/* ── Alerts (/api/v1/alerts/) ───────────────────────────────────────────── */
export interface AlertItem {
  id: number;
  level: string;
  title: string;
  body?: string;
  created_at: string;
  acked_at: string | null;
  resolved_at: string | null;
}

export function useAlerts() {
  return useFetch<{ results?: AlertItem[]; count?: number } | AlertItem[]>("/api/v1/alerts/");
}

/* ── Ops metrics (/api/v1/ops/metrics) ─────────────────────────────────── */
export interface OpsMetrics {
  queued: number;
  running: number;
  failed_last_24h: number;
  circuit_open: string[];
}

export function useOpsMetrics() {
  return useFetch<OpsMetrics>("/api/v1/ops/metrics");
}

/* ── Knowledge articles (/api/knowledge/articles/) ──────────────────────── */
export interface ArticleItem {
  id: number;
  title: string;
  category?: { name: string } | null;
  created_at?: string;
  updated_at?: string;
}

export function useArticles() {
  return useFetch<{ results?: ArticleItem[]; count?: number } | ArticleItem[]>("/api/knowledge/articles/");
}

/* ── Messages (/api/conversations/<id>/messages/) ───────────────────────── */
export interface MessageItem {
  id: number;
  conversation_id: number;
  sender_type: "customer" | "bot" | "agent" | "system";
  agent_name: string | null;
  body: string;
  payload: Record<string, unknown>;
  visibility: "public" | "internal";
  client_msg_id: string | null;
  created_at: string;
}

export function useMessages(convId: number | null) {
  const [msgs, setMsgs] = useState<MessageItem[]>([]);
  const [loading, setLoading] = useState(false);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    if (!convId) { setMsgs([]); return; }
    setLoading(true);
    const fetch_ = () =>
      api<MessageItem[]>(`/api/conversations/${convId}/messages/`)
        .then(d => { if (mounted.current) { setMsgs(Array.isArray(d) ? d : []); setLoading(false); } })
        .catch(() => { if (mounted.current) setLoading(false); });
    fetch_();
    const id = setInterval(fetch_, 5000);
    return () => { clearInterval(id); mounted.current = false; };
  }, [convId]);
  return { msgs, loading };
}

/* ── Me (/api/auth/me/) ─────────────────────────────────────────────────── */
export interface MeAgent {
  id: number;
  level: number;
  status: string;
  is_supervisor: boolean;
  role: "admin" | "operator";
}

export interface MeData {
  username: string;
  name: string;
  agent: MeAgent | null;
}

export function useMe() {
  return useFetch<MeData>("/api/auth/me/");
}

/* ── Tickets (/api/v1/tickets/) ─────────────────────────────────────────── */
export interface TicketItem {
  id: number;
  title: string;
  description: string;
  status: string;
  status_label: string;
  priority: number;
  priority_label: string;
  conversation_id: number | null;
  assigned_to: number | null;
  assigned_to_name: string | null;
  created_by: number | null;
  created_by_name: string | null;
  created_at: string;
  updated_at: string;
  resolved_at: string | null;
}

export interface TicketNote {
  id: number;
  body: string;
  is_internal: boolean;
  author: number | null;
  author_name: string | null;
  created_at: string;
}

export function useTickets(statusFilter?: string) {
  const path = statusFilter ? `/api/v1/tickets/?status=${statusFilter}` : "/api/v1/tickets/";
  return useFetch<TicketItem[]>(path, [statusFilter]);
}

export function useTicketNotes(ticketId: number | null) {
  const path = ticketId ? `/api/v1/tickets/${ticketId}/notes/` : null;
  const [notes, setNotes] = useState<TicketNote[]>([]);
  const [loading, setLoading] = useState(false);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    if (!path) { setNotes([]); return; }
    setLoading(true);
    api<TicketNote[]>(path)
      .then(d => { if (mounted.current) { setNotes(Array.isArray(d) ? d : []); setLoading(false); } })
      .catch(() => { if (mounted.current) setLoading(false); });
    return () => { mounted.current = false; };
  }, [path]);
  return { notes, loading };
}

/* ── Auth agents (/api/auth/agents/) ───────────────────────────────────── */
export interface AuthAgent {
  id: number;
  name: string;
  username: string;
  status: string;
  level: number;
  role: "admin" | "operator";
  is_supervisor: boolean;
}

export function useAuthAgents() {
  return useFetch<AuthAgent[]>("/api/auth/agents/");
}

/* ── helpers ─────────────────────────────────────────────────────────────── */
export function extractList<T>(raw: { results?: T[]; count?: number } | T[] | null): T[] {
  if (!raw) return [];
  if (Array.isArray(raw)) return raw;
  return raw.results ?? [];
}

export function fmtSeconds(s: number | null | undefined): string {
  if (s == null) return "—";
  const m = Math.floor(s / 60);
  const sec = Math.round(s % 60);
  return `${m}m ${String(sec).padStart(2, "0")}s`;
}
