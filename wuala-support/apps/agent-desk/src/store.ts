import type {
  AgentInfo,
  Conversation,
  Correction,
  Message,
  SocketState,
  TimelineEvent,
  TypingEvent,
} from "@wuala/support-sdk";
import { mergeMessages } from "@wuala/support-sdk";

export interface DeskState {
  me: AgentInfo | null;
  socket: SocketState;
  conversations: Record<number, Conversation>;
  messages: Record<number, Message[]>;
  events: Record<number, TimelineEvent[]>;
  corrections: Record<number, Correction[]>;
  loaded: Record<number, boolean>;
  typing: Record<number, TypingEvent | null>;
  unread: Record<number, number>;
  agents: AgentInfo[];
  selectedId: number | null;
  tab: "mine" | "queue";
}

export const initialState: DeskState = {
  me: null,
  socket: "connecting",
  conversations: {},
  messages: {},
  events: {},
  corrections: {},
  loaded: {},
  typing: {},
  unread: {},
  agents: [],
  selectedId: null,
  tab: "mine",
};

export type Action =
  | { type: "socket"; state: SocketState }
  | { type: "hello"; data: { agent: AgentInfo; mine: Conversation[]; queue: Conversation[]; agents: AgentInfo[] } }
  | { type: "upsert"; conversation: Conversation }
  | {
      type: "detail";
      id: number;
      data: { conversation: Conversation; messages: Message[]; events: TimelineEvent[]; corrections: Correction[] };
    }
  | { type: "messages"; id: number; messages: Message[] }
  | { type: "message"; message: Message }
  | { type: "event"; event: TimelineEvent }
  | { type: "correction"; correction: Correction }
  | { type: "typing"; typing: TypingEvent }
  | { type: "agentStatus"; agent_id: number; name: string; status: AgentInfo["status"] }
  | { type: "select"; id: number | null }
  | { type: "tab"; tab: DeskState["tab"] }
  | { type: "msgFailed"; id: number; client_msg_id: string };

export function reducer(s: DeskState, a: Action): DeskState {
  switch (a.type) {
    case "socket":
      return { ...s, socket: a.state };
    case "hello": {
      const conversations = { ...s.conversations };
      // La cola se reemplaza (el snapshot es la verdad); los demás se conservan.
      for (const [id, c] of Object.entries(conversations)) if (c.status === "queued") delete conversations[+id];
      for (const c of [...a.data.mine, ...a.data.queue]) conversations[c.id] = c;
      return { ...s, me: a.data.agent, agents: a.data.agents, conversations };
    }
    case "upsert": {
      const c = a.conversation;
      return { ...s, conversations: { ...s.conversations, [c.id]: { ...s.conversations[c.id], ...c } } };
    }
    case "detail":
      return {
        ...s,
        conversations: { ...s.conversations, [a.id]: a.data.conversation },
        messages: { ...s.messages, [a.id]: mergeMessages(s.messages[a.id] || [], a.data.messages) },
        events: { ...s.events, [a.id]: a.data.events },
        corrections: { ...s.corrections, [a.id]: a.data.corrections },
        loaded: { ...s.loaded, [a.id]: true },
        unread: { ...s.unread, [a.id]: 0 },
      };
    case "messages":
      return { ...s, messages: { ...s.messages, [a.id]: mergeMessages(s.messages[a.id] || [], a.messages) } };
    case "message": {
      const m = a.message;
      const id = m.conversation_id;
      const conv = s.conversations[id];
      const isOpen = s.selectedId === id;
      const fromOthers = m.sender_type === "customer";
      return {
        ...s,
        messages: s.loaded[id] ? { ...s.messages, [id]: mergeMessages(s.messages[id] || [], [m]) } : s.messages,
        conversations: conv
          ? { ...s.conversations, [id]: { ...conv, last_message_at: m.created_at } }
          : s.conversations,
        unread: !isOpen && fromOthers ? { ...s.unread, [id]: (s.unread[id] || 0) + 1 } : s.unread,
        typing: fromOthers ? { ...s.typing, [id]: null } : s.typing,
      };
    }
    case "event": {
      const id = a.event.conversation_id!;
      if (!s.loaded[id]) return s;
      return { ...s, events: { ...s.events, [id]: [...(s.events[id] || []), a.event] } };
    }
    case "correction": {
      const id = a.correction.conversation_id;
      const list = (s.corrections[id] || []).filter((c) => c.id !== a.correction.id);
      return { ...s, corrections: { ...s.corrections, [id]: [a.correction, ...list].sort((x, y) => y.id - x.id) } };
    }
    case "typing": {
      const id = a.typing.conversation_id;
      if (!id) return s;
      return { ...s, typing: { ...s.typing, [id]: a.typing.is_typing ? a.typing : null } };
    }
    case "agentStatus": {
      const agents = s.agents.some((x) => x.id === a.agent_id)
        ? s.agents.map((x) => (x.id === a.agent_id ? { ...x, status: a.status } : x))
        : [...s.agents, { id: a.agent_id, name: a.name, status: a.status, level: 0 }];
      const me = s.me && s.me.id === a.agent_id ? { ...s.me, status: a.status } : s.me;
      return { ...s, agents, me };
    }
    case "select":
      return { ...s, selectedId: a.id, unread: a.id ? { ...s.unread, [a.id]: 0 } : s.unread };
    case "tab":
      return { ...s, tab: a.tab };
    case "msgFailed": {
      const list = (s.messages[a.id] || []).map((m) =>
        m.client_msg_id === a.client_msg_id ? { ...m, pending: false, failed: true } : m,
      );
      return { ...s, messages: { ...s.messages, [a.id]: list } };
    }
  }
}

export function mineList(s: DeskState): Conversation[] {
  return Object.values(s.conversations)
    .filter((c) => s.me && c.assigned_agent?.id === s.me.id && ["assigned", "resolved"].includes(c.status))
    .sort((a, b) => {
      if (a.status !== b.status) return a.status === "assigned" ? -1 : 1;
      return (b.last_message_at || "").localeCompare(a.last_message_at || "");
    });
}

export function queueList(s: DeskState): Conversation[] {
  return Object.values(s.conversations)
    .filter((c) => c.status === "queued")
    .sort((a, b) => (a.priority ?? 3) - (b.priority ?? 3) || (a.queued_at || "").localeCompare(b.queued_at || ""));
}
