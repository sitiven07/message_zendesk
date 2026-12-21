import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AckError, SupportSocket, type SocketState } from "./socket";

class FakeWebSocket {
  static CONNECTING = 0;
  static OPEN = 1;
  static CLOSING = 2;
  static CLOSED = 3;
  static instances: FakeWebSocket[] = [];
  readyState = FakeWebSocket.CONNECTING;
  sent: any[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((e: { data: string }) => void) | null = null;
  onclose: ((e: { code: number }) => void) | null = null;
  onerror: (() => void) | null = null;

  constructor(public url: string) {
    FakeWebSocket.instances.push(this);
  }
  send(data: string) {
    this.sent.push(JSON.parse(data));
  }
  close(code = 1006) {
    if (this.readyState === FakeWebSocket.CLOSED) return;
    this.readyState = FakeWebSocket.CLOSED;
    this.onclose?.({ code });
  }
  // helpers de prueba
  serverOpen() {
    this.readyState = FakeWebSocket.OPEN;
    this.onopen?.();
  }
  serverSend(msg: unknown) {
    this.onmessage?.({ data: typeof msg === "string" ? msg : JSON.stringify(msg) });
  }
}

const last = () => FakeWebSocket.instances[FakeWebSocket.instances.length - 1];

let urlCalls = 0;
const created: SupportSocket[] = [];
function make(opts: Partial<ConstructorParameters<typeof SupportSocket>[0]> = {}) {
  const s = new SupportSocket({ url: () => `ws://t/ws/?n=${++urlCalls}`, ...opts });
  created.push(s);
  return s;
}

beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal("WebSocket", FakeWebSocket);
  FakeWebSocket.instances = [];
  urlCalls = 0;
});
afterEach(() => {
  for (const s of created.splice(0)) s.close();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("SupportSocket", () => {
  it("conecta, notifica estados y entrega eventos a los suscriptores", () => {
    const s = make();
    const states: SocketState[] = [];
    s.onState((st) => states.push(st));
    const got: any[] = [];
    const all: any[] = [];
    const off = s.on("message.new", (d) => got.push(d));
    s.on("*", (_d, raw) => all.push(raw.type));
    s.connect();
    last().serverOpen();
    last().serverSend({ type: "message.new", data: { id: 1 } });
    off();
    last().serverSend({ type: "message.new", data: { id: 2 } });
    last().serverSend("{no json");
    expect(got).toEqual([{ id: 1 }]);
    expect(all).toEqual(["message.new", "message.new"]);
    expect(states).toEqual(["closed", "connecting", "open"]);
    s.close();
    expect(s.state).toBe("closed");
  });

  it("resuelve y rechaza peticiones por ack", async () => {
    const s = make().connect();
    last().serverOpen();
    const ok = s.request("message.send", { body: "hola" });
    const bad = s.request("message.send", { body: "x" });
    const [f1, f2] = last().sent;
    expect(f1).toMatchObject({ type: "message.send", ref: 1, body: "hola" });
    last().serverSend({ type: "ack", ref: f1.ref, ok: true, data: { id: 9 } });
    last().serverSend({ type: "ack", ref: f2.ref, ok: false, code: "invalid", message: "malo" });
    last().serverSend({ type: "ack", ref: 999, ok: true }); // ref desconocido: se ignora
    await expect(ok).resolves.toEqual({ id: 9 });
    await expect(bad).rejects.toMatchObject({ code: "invalid", message: "malo" });
  });

  it("ack negativo sin código ni mensaje usa valores por defecto", async () => {
    const s = make().connect();
    last().serverOpen();
    const p = s.request("x");
    last().serverSend({ type: "ack", ref: 1, ok: false });
    await expect(p).rejects.toEqual(new AckError("error", "Error"));
  });

  it("rechaza por timeout si no llega el ack", async () => {
    const s = make({ ackTimeoutMs: 100 }).connect();
    last().serverOpen();
    const p = s.request("x");
    vi.advanceTimersByTime(101);
    await expect(p).rejects.toMatchObject({ code: "timeout" });
  });

  it("encola mientras está desconectado y envía al abrir", () => {
    const s = make().connect();
    s.request("message.send", { body: "offline" }).catch(() => {});
    s.send("typing", { is_typing: true }); // sin conexión: se descarta
    expect(last().sent).toEqual([]);
    last().serverOpen();
    expect(last().sent.map((f) => f.body)).toEqual(["offline"]);
    s.send("typing", { is_typing: true });
    expect(last().sent[1]).toEqual({ type: "typing", is_typing: true });
  });

  it("reconecta con backoff y recalcula la URL", () => {
    vi.spyOn(Math, "random").mockReturnValue(0.5);
    const s = make({ maxBackoffMs: 1000 }).connect();
    last().serverOpen();
    last().close(1006);
    expect(s.state).toBe("reconnecting");
    vi.advanceTimersByTime(375); // base 500 → 250 + 0.5*250
    expect(FakeWebSocket.instances).toHaveLength(2);
    expect(last().url).toBe("ws://t/ws/?n=2");
    last().close(1006); // falla de nuevo antes de abrir → intento 2
    vi.advanceTimersByTime(749);
    expect(FakeWebSocket.instances).toHaveLength(2);
    vi.advanceTimersByTime(1);
    expect(FakeWebSocket.instances).toHaveLength(3);
    last().serverOpen();
    expect(s.state).toBe("open");
  });

  it("usa el backoff máximo por defecto", () => {
    vi.spyOn(Math, "random").mockReturnValue(0);
    const s = make().connect();
    for (let i = 0; i < 8; i++) {
      last().close(1006);
      vi.runOnlyPendingTimers();
    }
    expect(s.state).toBe("reconnecting");
    expect(FakeWebSocket.instances).toHaveLength(9);
  });

  it.each([4401, 4404])("el código %i es fatal: no reintenta", (code) => {
    const s = make().connect();
    const fatal = vi.fn();
    s.on("fatal", fatal);
    last().serverOpen();
    last().close(code);
    vi.advanceTimersByTime(60_000);
    expect(s.state).toBe("fatal");
    expect(fatal).toHaveBeenCalledWith({ code }, expect.anything());
    expect(FakeWebSocket.instances).toHaveLength(1);
  });

  it("onerror cierra el socket y close() detiene la reconexión", () => {
    const s = make().connect();
    last().serverOpen();
    s.close();
    expect(last().readyState).toBe(FakeWebSocket.CLOSED);
    vi.advanceTimersByTime(60_000);
    expect(FakeWebSocket.instances).toHaveLength(1);
    const s2 = make().connect();
    last().onerror?.();
    expect(s2.state).toBe("reconnecting");
    s2.close();
  });

  it("ignora el cierre de un socket viejo", () => {
    const s = make().connect();
    const first = last();
    first.close(1006);
    vi.runOnlyPendingTimers();
    const onclose = first.onclose!;
    onclose({ code: 1006 }); // cierre tardío del socket anterior
    expect(FakeWebSocket.instances).toHaveLength(2);
    expect(s.state).toBe("reconnecting");
  });

  it("heartbeat: envía ping, el pong cancela el cierre y sin pong se reconecta", () => {
    const s = make({ heartbeatMs: 1000 }).connect();
    last().serverOpen();
    vi.advanceTimersByTime(1000);
    expect(last().sent[last().sent.length - 1]).toMatchObject({ type: "ping" });
    last().serverSend({ type: "pong" });
    vi.advanceTimersByTime(9_999);
    expect(last().readyState).toBe(FakeWebSocket.OPEN);
    vi.advanceTimersByTime(1);
    vi.advanceTimersByTime(10_000); // sin pong
    expect(s.state).toBe("reconnecting");
  });

  it("heartbeat no envía si el socket no está abierto", () => {
    make({ heartbeatMs: 1000 }).connect();
    last().serverOpen();
    last().readyState = FakeWebSocket.CLOSING;
    vi.advanceTimersByTime(1000);
    expect(last().sent).toEqual([]);
  });

  it("usa el heartbeat por defecto", () => {
    make().connect();
    last().serverOpen();
    vi.advanceTimersByTime(25_000);
    expect(last().sent[last().sent.length - 1]).toMatchObject({ type: "ping" });
  });

  it("reintenta de inmediato al volver la red o la pestaña", () => {
    const s = make().connect();
    window.dispatchEvent(new Event("online")); // no está reconectando: nada
    expect(FakeWebSocket.instances).toHaveLength(1);
    last().close(1006);
    window.dispatchEvent(new Event("online"));
    expect(FakeWebSocket.instances).toHaveLength(2);
    last().close(1006);
    const vis = vi.spyOn(document, "visibilityState", "get");
    vis.mockReturnValue("hidden");
    document.dispatchEvent(new Event("visibilitychange"));
    expect(FakeWebSocket.instances).toHaveLength(2);
    vis.mockReturnValue("visible");
    document.dispatchEvent(new Event("visibilitychange"));
    expect(FakeWebSocket.instances).toHaveLength(3);
    s.close();
    last().close(1006);
    document.dispatchEvent(new Event("visibilitychange"));
    expect(FakeWebSocket.instances).toHaveLength(3);
  });
});
