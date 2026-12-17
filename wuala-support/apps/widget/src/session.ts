import { apiUrl } from "@wuala/support-sdk";

const KEY = "wuala-support-session";

export interface Session {
  token: string;
  conversation_id: number;
  name: string;
}

export function loadSession(): Session | null {
  try {
    return JSON.parse(localStorage.getItem(KEY) || "null");
  } catch {
    return null;
  }
}

export function saveSession(s: Session | null) {
  if (s) localStorage.setItem(KEY, JSON.stringify(s));
  else localStorage.removeItem(KEY);
}

export interface StartForm {
  name: string;
  email?: string;
  phone?: string;
  external_id?: string;
}

export async function startSession(form: StartForm, resumeToken?: string): Promise<Session> {
  const res = await fetch(apiUrl("/api/widget/session/"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...form, resume_token: resumeToken || "" }),
  });
  if (!res.ok) {
    const detail = await res.json().catch(() => ({}));
    throw new Error(Object.values(detail).flat().join(" ") || "No pudimos iniciar el chat");
  }
  const data = await res.json();
  return { token: data.token, conversation_id: data.conversation_id, name: form.name };
}
