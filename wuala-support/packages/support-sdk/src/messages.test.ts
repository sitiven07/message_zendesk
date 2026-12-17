import { afterEach, describe, expect, it, vi } from "vitest";
import { apiUrl, lastMessageId, mergeMessages, newClientId, optimisticMessage, wsUrl } from "./messages";
import type { Message } from "./types";

const msg = (id: number, extra: Partial<Message> = {}): Message => ({
  id,
  conversation_id: 1,
  sender_type: "customer",
  agent_name: null,
  body: `m${id}`,
  payload: {},
  visibility: "public",
  client_msg_id: null,
  created_at: "2026-01-01T00:00:00Z",
  ...extra,
});

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe("mergeMessages", () => {
  it("devuelve la misma lista si no llega nada", () => {
    const current = [msg(1)];
    expect(mergeMessages(current, [])).toBe(current);
  });

  it("ordena por id y deduplica", () => {
    const out = mergeMessages([msg(3), msg(1)], [msg(2), msg(3, { body: "nuevo" })]);
    expect(out.map((m) => m.id)).toEqual([1, 2, 3]);
    expect(out[2].body).toBe("nuevo");
  });

  it("reemplaza el optimista cuando llega la confirmación y conserva los demás", () => {
    const pending = optimisticMessage(1, "hola", "customer", { client_msg_id: "a" });
    const failed = msg(Number.MAX_SAFE_INTEGER, { failed: true, client_msg_id: "b" });
    const noId = msg(Number.MAX_SAFE_INTEGER, { pending: true, client_msg_id: null });
    const out = mergeMessages([msg(1), pending, failed, noId], [msg(5, { client_msg_id: "a" })]);
    expect(out.map((m) => m.client_msg_id)).toEqual([null, "a", "b", null]);
    expect(out[1].pending).toBeUndefined();
  });
});

describe("lastMessageId", () => {
  it("ignora optimistas y fallidos", () => {
    expect(lastMessageId([])).toBe(0);
    expect(lastMessageId([msg(4), msg(9, { pending: true }), msg(7, { failed: true }), msg(2)])).toBe(4);
  });
});

describe("newClientId", () => {
  it("usa crypto.randomUUID si existe", () => {
    expect(newClientId()).toMatch(/^[0-9a-f-]{36}$/);
  });

  it("tiene un plan B sin crypto", () => {
    vi.stubGlobal("crypto", undefined);
    expect(newClientId()).toMatch(/^\d+-[0-9a-f]+$/);
  });

  it("tiene un plan B si crypto no trae randomUUID", () => {
    vi.stubGlobal("crypto", {});
    expect(newClientId()).toMatch(/^\d+-[0-9a-f]+$/);
  });
});

describe("optimisticMessage", () => {
  it("crea un mensaje pendiente con valores por defecto", () => {
    const m = optimisticMessage(7, "hola", "agent");
    expect(m).toMatchObject({
      conversation_id: 7,
      body: "hola",
      sender_type: "agent",
      pending: true,
      visibility: "public",
    });
    expect(m.client_msg_id).toBeTruthy();
  });
});

describe("URLs", () => {
  it("wsUrl usa VITE_WS_URL si existe", () => {
    vi.stubEnv("VITE_WS_URL", "wss://ws.example.com");
    expect(wsUrl("/ws/chat/", { token: "t k", after: 3 })).toBe("wss://ws.example.com/ws/chat/?token=t+k&after=3");
  });

  it("wsUrl deriva el esquema de la página", () => {
    vi.stubEnv("VITE_WS_URL", "");
    expect(wsUrl("/ws/", { a: 1 }, { protocol: "https:", host: "x.co" })).toBe("wss://x.co/ws/?a=1");
    expect(wsUrl("/ws/", { a: 1 }, { protocol: "http:", host: "x.co" })).toBe("ws://x.co/ws/?a=1");
    expect(wsUrl("/ws/", {})).toBe(`ws://${location.host}/ws/?`);
  });

  it("apiUrl antepone VITE_API_URL si existe", () => {
    vi.stubEnv("VITE_API_URL", "https://api.example.com");
    expect(apiUrl("/api/x/")).toBe("https://api.example.com/api/x/");
    vi.stubEnv("VITE_API_URL", "");
    expect(apiUrl("/api/x/")).toBe("/api/x/");
  });
});
