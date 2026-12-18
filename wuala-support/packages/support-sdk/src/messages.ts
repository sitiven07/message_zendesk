import type { Message } from "./types";

/**
 * Fusiona mensajes por `id` manteniendo el orden del servidor y reemplaza los
 * optimistas (mismo client_msg_id) cuando llega la confirmación.
 */
export function mergeMessages(current: Message[], incoming: Message[]): Message[] {
  if (!incoming.length) return current;
  const byId = new Map<number, Message>();
  const confirmedClientIds = new Set<string>();
  for (const m of current) if (!m.pending && !m.failed) byId.set(m.id, m);
  for (const m of incoming) {
    byId.set(m.id, m);
    if (m.client_msg_id) confirmedClientIds.add(m.client_msg_id);
  }
  const optimistic = current.filter((m) => (m.pending || m.failed) && !confirmedClientIds.has(m.client_msg_id || ""));
  return [...[...byId.values()].sort((a, b) => a.id - b.id), ...optimistic];
}

export function lastMessageId(list: Message[]): number {
  let max = 0;
  for (const m of list) if (!m.pending && !m.failed && m.id > max) max = m.id;
  return max;
}

export function newClientId(): string {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

export function optimisticMessage(
  conversationId: number,
  body: string,
  sender: Message["sender_type"],
  extra: Partial<Message> = {},
): Message {
  return {
    id: Number.MAX_SAFE_INTEGER,
    conversation_id: conversationId,
    sender_type: sender,
    agent_name: null,
    body,
    payload: {},
    visibility: "public",
    client_msg_id: newClientId(),
    created_at: new Date().toISOString(),
    pending: true,
    ...extra,
  };
}

export function wsUrl(
  path: string,
  params: Record<string, string | number>,
  loc: Pick<Location, "protocol" | "host"> = location,
): string {
  const env = (import.meta as unknown as { env?: Record<string, string> }).env ?? {};
  const base: string = env.VITE_WS_URL || `${loc.protocol === "https:" ? "wss" : "ws"}://${loc.host}`;
  const qs = new URLSearchParams(Object.entries(params).map(([k, v]) => [k, String(v)]));
  return `${base}${path}?${qs}`;
}

export function apiUrl(path: string): string {
  const env = (import.meta as unknown as { env?: Record<string, string> }).env ?? {};
  return `${env.VITE_API_URL || ""}${path}`;
}
