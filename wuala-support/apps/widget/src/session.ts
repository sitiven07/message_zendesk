import { apiUrl } from "@wuala/support-sdk";

const KEY = "wuala-support-session";

export interface Session {
  token: string;
  conversation_id: number;
  name: string;
}

/** Clave de almacenamiento: la del widget sin clave (P10) o una por widget instalable (`ws:<key>:session`). */
export function storageKey(widgetKey?: string): string {
  return widgetKey ? `ws:${widgetKey}:session` : KEY;
}

export function loadSession(widgetKey?: string): Session | null {
  try {
    return JSON.parse(localStorage.getItem(storageKey(widgetKey)) || "null");
  } catch {
    return null;
  }
}

export function saveSession(s: Session | null, widgetKey?: string) {
  try {
    if (s) localStorage.setItem(storageKey(widgetKey), JSON.stringify(s));
    else localStorage.removeItem(storageKey(widgetKey));
  } catch {
    // almacenamiento bloqueado (iframe de terceros en modo privado): la sesión vive en memoria
  }
}

export interface StartForm {
  name: string;
  email?: string;
  phone?: string;
  external_id?: string;
}

export interface WidgetOptions {
  widgetKey: string;
  hostOrigin: string;
}

export function errorMessage(detail: unknown, fallback: string): string {
  if (detail && typeof detail === "object") {
    const d = detail as Record<string, unknown>;
    if (typeof d.detail === "string") return d.detail;
    const text = Object.values(d).flat().join(" ");
    if (text) return text;
  }
  return fallback;
}

export async function startSession(form: StartForm, resumeToken?: string, widget?: WidgetOptions): Promise<Session> {
  const extra = widget ? { widget_key: widget.widgetKey, host_origin: widget.hostOrigin } : {};
  const res = await fetch(apiUrl("/api/widget/session/"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...form, resume_token: resumeToken || "", ...extra }),
  });
  if (!res.ok) {
    const detail = await res.json().catch(() => ({}));
    throw new Error(errorMessage(detail, "No pudimos iniciar el chat"));
  }
  const data = await res.json();
  return { token: data.token, conversation_id: data.conversation_id, name: form.name };
}

export interface Identity {
  name?: string;
  email?: string;
  external_id?: string;
}

/** BR-WG-07: datos que pasa la página anfitriona (se guardan como NO verificados). */
export async function identify(token: string, identity: Identity): Promise<boolean> {
  const res = await fetch(apiUrl("/api/widget/customer/"), {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token, ...identity }),
  });
  return res.ok;
}
