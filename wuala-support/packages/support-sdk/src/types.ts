export type SenderType = "customer" | "bot" | "agent" | "system";
export type ConversationStatus = "bot" | "queued" | "assigned" | "resolved" | "closed";
export type AgentStatus = "online" | "away" | "offline";

export interface QuickOption {
  label: string;
  value: string;
}

export interface Message {
  id: number;
  conversation_id: number;
  sender_type: SenderType;
  agent_name: string | null;
  body: string;
  payload: { options?: QuickOption[]; value?: string; source?: { title: string } | null; [k: string]: unknown };
  visibility: "public" | "internal";
  client_msg_id: string | null;
  created_at: string;
  /** Solo en cliente: mensaje optimista aún no confirmado. */
  pending?: boolean;
  failed?: boolean;
}

export interface Conversation {
  id: number;
  status: ConversationStatus;
  bot_state: string;
  category: string | null;
  topic: string | null;
  attempts: number;
  required_level: number;
  assigned_agent: { id: number; name: string } | null;
  created_at: string;
  last_message_at: string | null;
  // Solo vista de agentes
  customer?: { id: number; name: string; email: string; phone: string; external_id: string };
  priority?: number;
  context?: Record<string, unknown>;
  escalation_reason?: string;
  queued_at?: string | null;
  assigned_at?: string | null;
  csat?: number | null;
  channel?: string | null;
}

export interface TimelineEvent {
  id: number;
  kind: string;
  data: Record<string, unknown>;
  created_at: string;
  conversation_id?: number;
}

export type CorrectionStatus = "proposed" | "approved" | "running" | "executed" | "failed" | "rejected";

export interface Correction {
  id: number;
  conversation_id: number;
  rule: string;
  operation_id: string;
  params: Record<string, unknown>;
  body: Record<string, unknown>;
  facts: Record<string, unknown>;
  status: CorrectionStatus;
  response: Record<string, unknown>;
  error: string;
  decided_by: string | null;
  created_at: string;
  executed_at: string | null;
}

export interface AgentInfo {
  id: number;
  name: string;
  level: number;
  status: AgentStatus;
  is_supervisor?: boolean;
  max_concurrent?: number;
}

export interface TypingEvent {
  role: "customer" | "agent" | "bot";
  name?: string;
  is_typing: boolean;
  conversation_id?: number;
}

/** Evento servidor → cliente */
export interface ServerEvent<T = any> {
  type: string;
  data: T;
  ref?: number;
  ok?: boolean;
  code?: string;
  message?: string;
}
