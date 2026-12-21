/**
 * Cliente WebSocket robusto para el soporte:
 *  - reconexión con backoff exponencial + jitter
 *  - heartbeat (ping/pong) para detectar conexiones zombis
 *  - cola de salida mientras está desconectado (no se pierden mensajes)
 *  - request/ack con `ref` → Promise
 *  - resincronización: la URL se recalcula en cada intento (p.ej. ?after=<último id>)
 *  - códigos 4401/4404 = sesión inválida → no reintenta
 */
import type { ServerEvent } from "./types";

export type SocketState = "connecting" | "open" | "reconnecting" | "closed" | "fatal";
type Listener = (data: any, raw: ServerEvent) => void;

export interface SupportSocketOptions {
  /** Se llama en cada (re)conexión, para incluir token y `after` actualizados. */
  url: () => string;
  heartbeatMs?: number;
  ackTimeoutMs?: number;
  maxBackoffMs?: number;
}

export class AckError extends Error {
  constructor(
    public code: string,
    message: string,
  ) {
    super(message);
  }
}

export class SupportSocket {
  private ws: WebSocket | null = null;
  private listeners = new Map<string, Set<Listener>>();
  private stateListeners = new Set<(s: SocketState) => void>();
  private outbox: string[] = [];
  private pending = new Map<number, { resolve: (v: any) => void; reject: (e: Error) => void; timer: number }>();
  private seq = 1;
  private attempt = 0;
  private heartbeat?: number;
  private pongTimer?: number;
  private reconnectTimer?: number;
  private stopped = false;
  state: SocketState = "closed";

  constructor(private opts: SupportSocketOptions) {}

  connect() {
    this.stopped = false;
    this.open();
    window.addEventListener("online", this.onOnline);
    document.addEventListener("visibilitychange", this.onVisible);
    return this;
  }

  close() {
    this.stopped = true;
    window.removeEventListener("online", this.onOnline);
    document.removeEventListener("visibilitychange", this.onVisible);
    this.clearTimers();
    this.ws?.close(1000);
    this.setState("closed");
  }

  on(type: string, fn: Listener) {
    if (!this.listeners.has(type)) this.listeners.set(type, new Set());
    this.listeners.get(type)!.add(fn);
    return () => this.listeners.get(type)!.delete(fn);
  }

  onState(fn: (s: SocketState) => void) {
    this.stateListeners.add(fn);
    fn(this.state);
    return () => this.stateListeners.delete(fn);
  }

  /** Envío sin confirmación (typing). Se descarta si no hay conexión. */
  send(type: string, payload: Record<string, unknown> = {}) {
    if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(JSON.stringify({ type, ...payload }));
  }

  /** Envío con confirmación. Si está desconectado se encola y sale al reconectar. */
  request<T = any>(type: string, payload: Record<string, unknown> = {}): Promise<T> {
    const ref = this.seq++;
    const frame = JSON.stringify({ type, ref, ...payload });
    return new Promise<T>((resolve, reject) => {
      const timer = window.setTimeout(() => {
        this.pending.delete(ref);
        reject(new AckError("timeout", "Sin respuesta del servidor"));
      }, this.opts.ackTimeoutMs ?? 15000);
      this.pending.set(ref, { resolve, reject, timer });
      if (this.ws?.readyState === WebSocket.OPEN) this.ws.send(frame);
      else this.outbox.push(frame);
    });
  }

  // ------------------------------------------------------------------ interno
  private open() {
    this.clearTimers();
    this.setState(this.attempt === 0 ? "connecting" : "reconnecting");
    const ws = new WebSocket(this.opts.url());
    this.ws = ws;

    ws.onopen = () => {
      this.attempt = 0;
      this.setState("open");
      for (const frame of this.outbox.splice(0)) ws.send(frame);
      this.startHeartbeat();
    };
    ws.onmessage = (e) => {
      let msg: ServerEvent;
      try {
        msg = JSON.parse(e.data);
      } catch {
        return;
      }
      if (msg.type === "pong") {
        window.clearTimeout(this.pongTimer);
        return;
      }
      if (msg.type === "ack" && msg.ref != null) {
        const p = this.pending.get(msg.ref);
        if (p) {
          window.clearTimeout(p.timer);
          this.pending.delete(msg.ref);
          msg.ok ? p.resolve(msg.data) : p.reject(new AckError(msg.code || "error", msg.message || "Error"));
        }
        return;
      }
      this.emit(msg.type, msg);
      this.emit("*", msg);
    };
    ws.onclose = (e) => {
      this.clearTimers();
      if (this.ws !== ws) return;
      if (e.code === 4401 || e.code === 4404) {
        this.setState("fatal");
        this.emit("fatal", { type: "fatal", data: { code: e.code } });
        return;
      }
      if (!this.stopped) this.scheduleReconnect();
    };
    ws.onerror = () => ws.close();
  }

  private scheduleReconnect() {
    this.attempt += 1;
    const base = Math.min(this.opts.maxBackoffMs ?? 15000, 500 * 2 ** (this.attempt - 1));
    const delay = base / 2 + Math.random() * (base / 2);
    this.setState("reconnecting");
    this.reconnectTimer = window.setTimeout(() => this.open(), delay);
  }

  private startHeartbeat() {
    const every = this.opts.heartbeatMs ?? 25000;
    this.heartbeat = window.setInterval(() => {
      if (this.ws?.readyState !== WebSocket.OPEN) return;
      this.ws.send(JSON.stringify({ type: "ping", t: Date.now() }));
      this.pongTimer = window.setTimeout(() => this.ws?.close(), 10000);
    }, every);
  }

  private clearTimers() {
    window.clearInterval(this.heartbeat);
    window.clearTimeout(this.pongTimer);
    window.clearTimeout(this.reconnectTimer);
  }

  private onOnline = () => {
    if (this.state === "reconnecting") this.open();
  };

  private onVisible = () => {
    if (document.visibilityState === "visible" && this.state === "reconnecting") this.open();
  };

  private emit(type: string, msg: ServerEvent) {
    this.listeners.get(type)?.forEach((fn) => fn(msg.data, msg));
  }

  private setState(s: SocketState) {
    this.state = s;
    this.stateListeners.forEach((fn) => fn(s));
  }
}
