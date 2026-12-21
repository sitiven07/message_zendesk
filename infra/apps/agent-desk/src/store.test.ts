import type { AgentInfo, Conversation, Correction, Message, TimelineEvent } from "@wuala/support-sdk";
import { describe, expect, it } from "vitest";
import { type DeskState, initialState, mineList, queueList, reducer } from "./store";

const me: AgentInfo = { id: 1, name: "Ana", level: 3, status: "online" };
const conv = (id: number, extra: Partial<Conversation> = {}): Conversation => ({
  id,
  status: "assigned",
  bot_state: "human",
  category: null,
  topic: null,
  attempts: 0,
  required_level: 3,
  assigned_agent: { id: 1, name: "Ana" },
  created_at: "2026-01-01T00:00:00Z",
  last_message_at: null,
  ...extra,
});
const msg = (id: number, extra: Partial<Message> = {}): Message => ({
  id,
  conversation_id: 1,
  sender_type: "customer",
  agent_name: null,
  body: "x",
  payload: {},
  visibility: "public",
  client_msg_id: null,
  created_at: `2026-01-01T00:00:0${id % 10}Z`,
  ...extra,
});
const corr = (id: number, conversation_id = 1): Correction => ({
  id,
  conversation_id,
  rule: "r",
  operation_id: "op",
  params: {},
  body: {},
  facts: {},
  status: "proposed",
  response: {},
  error: "",
  decided_by: null,
  created_at: "",
  executed_at: null,
});
const ev = (id: number, conversation_id = 1): TimelineEvent => ({
  id,
  kind: "k",
  data: {},
  created_at: "",
  conversation_id,
});
const state = (over: Partial<DeskState> = {}): DeskState => ({ ...initialState, ...over });

describe("reducer", () => {
  it("socket y tab", () => {
    expect(reducer(state(), { type: "socket", state: "open" }).socket).toBe("open");
    expect(reducer(state(), { type: "tab", tab: "queue" }).tab).toBe("queue");
  });

  it("hello reemplaza la cola y conserva los demás", () => {
    const s = state({ conversations: { 1: conv(1, { status: "queued" }), 2: conv(2, { status: "resolved" }) } });
    const out = reducer(s, {
      type: "hello",
      data: { agent: me, mine: [conv(3)], queue: [conv(4, { status: "queued" })], agents: [me] },
    });
    expect(Object.keys(out.conversations).map(Number)).toEqual([2, 3, 4]);
    expect(out.me).toEqual(me);
    expect(out.agents).toEqual([me]);
  });

  it("upsert crea o fusiona", () => {
    const s1 = reducer(state(), { type: "upsert", conversation: conv(1) });
    const s2 = reducer(s1, { type: "upsert", conversation: { ...conv(1), status: "resolved" } });
    expect(s2.conversations[1].status).toBe("resolved");
  });

  it("detail carga mensajes, eventos, correcciones y limpia no leídos", () => {
    const data = { conversation: conv(1), messages: [msg(2)], events: [ev(1)], corrections: [corr(1)] };
    const fresh = reducer(state({ unread: { 1: 3 } }), { type: "detail", id: 1, data });
    expect(fresh.messages[1].map((m) => m.id)).toEqual([2]);
    expect(fresh.loaded[1]).toBe(true);
    expect(fresh.unread[1]).toBe(0);
    const merged = reducer(state({ messages: { 1: [msg(1)] } }), { type: "detail", id: 1, data });
    expect(merged.messages[1].map((m) => m.id)).toEqual([1, 2]);
  });

  it("messages fusiona con o sin historial previo", () => {
    expect(reducer(state(), { type: "messages", id: 1, messages: [msg(1)] }).messages[1]).toHaveLength(1);
    expect(
      reducer(state({ messages: { 1: [msg(1)] } }), { type: "messages", id: 1, messages: [msg(2)] }).messages[1],
    ).toHaveLength(2);
  });

  describe("message", () => {
    it("del cliente, conversación cargada y no abierta: suma no leídos y corta el typing", () => {
      const s = state({
        loaded: { 1: true },
        messages: { 1: [msg(1)] },
        conversations: { 1: conv(1) },
        unread: { 1: 2 },
        typing: { 1: { conversation_id: 1, is_typing: true } as any },
      });
      const out = reducer(s, { type: "message", message: msg(2) });
      expect(out.messages[1]).toHaveLength(2);
      expect(out.unread[1]).toBe(3);
      expect(out.typing[1]).toBeNull();
      expect(out.conversations[1].last_message_at).toBe(msg(2).created_at);
    });

    it("primer no leído de una conversación cargada sin mensajes previos", () => {
      const out = reducer(state({ loaded: { 1: true } }), { type: "message", message: msg(1) });
      expect(out.unread[1]).toBe(1);
      expect(out.messages[1]).toHaveLength(1);
    });

    it("no cargada, desconocida, abierta o propia: no toca mensajes ni no leídos", () => {
      const s = state({ selectedId: 1 });
      const out = reducer(s, { type: "message", message: msg(1) });
      expect(out.messages).toBe(s.messages);
      expect(out.conversations).toBe(s.conversations);
      expect(out.unread).toBe(s.unread);
      const own = reducer(state(), { type: "message", message: msg(1, { sender_type: "agent" }) });
      expect(own.unread).toEqual({});
      expect(own.typing).toEqual({});
    });
  });

  it("event solo se añade si la conversación está cargada", () => {
    const s = state();
    expect(reducer(s, { type: "event", event: ev(1) })).toBe(s);
    expect(reducer(state({ loaded: { 1: true } }), { type: "event", event: ev(1) }).events[1]).toHaveLength(1);
    const prev = state({ loaded: { 1: true }, events: { 1: [ev(1)] } });
    expect(reducer(prev, { type: "event", event: ev(2) }).events[1].map((e) => e.id)).toEqual([1, 2]);
  });

  it("correction reemplaza por id y ordena descendente", () => {
    const first = reducer(state(), { type: "correction", correction: corr(1) });
    const s = reducer(first, { type: "correction", correction: corr(3) });
    const updated = reducer(s, { type: "correction", correction: { ...corr(1), status: "executed" } });
    expect(updated.corrections[1].map((c) => [c.id, c.status])).toEqual([
      [3, "proposed"],
      [1, "executed"],
    ]);
  });

  it("typing con y sin conversación", () => {
    const s = state();
    expect(reducer(s, { type: "typing", typing: { is_typing: true } as any })).toBe(s);
    const on = reducer(s, { type: "typing", typing: { conversation_id: 1, is_typing: true } as any });
    expect(on.typing[1]).toBeTruthy();
    expect(
      reducer(on, { type: "typing", typing: { conversation_id: 1, is_typing: false } as any }).typing[1],
    ).toBeNull();
  });

  it("agentStatus actualiza, agrega y refleja en me", () => {
    const s = state({ me, agents: [me] });
    const upd = reducer(s, { type: "agentStatus", agent_id: 1, name: "Ana", status: "away" });
    expect(upd.agents[0].status).toBe("away");
    expect(upd.me?.status).toBe("away");
    const add = reducer(s, { type: "agentStatus", agent_id: 2, name: "Luis", status: "online" });
    expect(add.agents).toHaveLength(2);
    expect(add.agents[1]).toEqual({ id: 2, name: "Luis", status: "online", level: 0 });
    expect(add.me).toBe(s.me);
    const multi = reducer(state({ agents: [me, { ...me, id: 5 }] }), {
      type: "agentStatus",
      agent_id: 5,
      name: "",
      status: "offline",
    });
    expect(multi.agents.map((a) => a.status)).toEqual(["online", "offline"]);
    expect(reducer(state(), { type: "agentStatus", agent_id: 1, name: "Ana", status: "away" }).me).toBeNull();
  });

  it("select limpia no leídos solo con id", () => {
    expect(reducer(state({ unread: { 1: 4 } }), { type: "select", id: 1 }).unread[1]).toBe(0);
    const s = state({ unread: { 1: 4 } });
    const out = reducer(s, { type: "select", id: null });
    expect(out.selectedId).toBeNull();
    expect(out.unread).toBe(s.unread);
  });

  it("msgFailed marca el optimista fallido", () => {
    const s = state({
      messages: { 1: [msg(1, { client_msg_id: "a", pending: true }), msg(2, { client_msg_id: "b" })] },
    });
    const out = reducer(s, { type: "msgFailed", id: 1, client_msg_id: "a" });
    expect(out.messages[1][0]).toMatchObject({ pending: false, failed: true });
    expect(out.messages[1][1]).toBe(s.messages[1][1]);
    expect(reducer(state(), { type: "msgFailed", id: 9, client_msg_id: "a" }).messages[9]).toEqual([]);
  });
});

describe("selectores", () => {
  it("mineList: vacío sin sesión; asignados primero y luego por último mensaje", () => {
    const conversations = {
      1: conv(1, { status: "resolved", last_message_at: "2026-01-03" }),
      2: conv(2, { last_message_at: "2026-01-01" }),
      3: conv(3, { last_message_at: null }),
      4: conv(4, { last_message_at: "2026-01-02" }),
      5: conv(5, { assigned_agent: { id: 9, name: "Otro" } }),
      6: conv(6, { status: "closed" }),
      7: conv(7, { assigned_agent: null }),
      8: conv(8, { status: "resolved", last_message_at: null }),
    };
    expect(mineList(state({ conversations }))).toEqual([]);
    expect(mineList(state({ me, conversations })).map((c) => c.id)).toEqual([4, 2, 3, 1, 8]);
  });

  it("queueList: por prioridad y luego por antigüedad en cola", () => {
    const conversations = {
      1: conv(1, { status: "queued", priority: 3, queued_at: "2026-01-01" }),
      2: conv(2, { status: "queued", priority: 1, queued_at: "2026-01-05" }),
      3: conv(3, { status: "queued", queued_at: null }),
      4: conv(4, { status: "queued", priority: 3, queued_at: "2026-01-02" }),
      5: conv(5, { status: "assigned" }),
      6: conv(6, { status: "queued", priority: 3 }),
    };
    expect(queueList(state({ conversations })).map((c) => c.id)).toEqual([2, 3, 6, 1, 4]);
  });
});
