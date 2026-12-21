"use client";

const KEY = "wuala-desk-auth";

const BACKEND = process.env.NEXT_PUBLIC_BACKEND_API ?? "";
function apiUrl(path: string) { return `${BACKEND}${path}`; }

interface Tokens {
  access: string;
  refresh: string;
}

export function getTokens(): Tokens | null {
  if (typeof window === "undefined") return null;
  try {
    return JSON.parse(localStorage.getItem(KEY) || "null");
  } catch {
    return null;
  }
}

function setTokens(t: Tokens | null) {
  if (t) localStorage.setItem(KEY, JSON.stringify(t));
  else localStorage.removeItem(KEY);
}

export function logout() {
  setTokens(null);
  if (typeof window !== "undefined") window.location.href = "/";
}

export async function login(username: string, password: string) {
  const res = await fetch(apiUrl("/api/auth/token/"), {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  if (!res.ok) throw new Error("Usuario o contraseña incorrectos");
  setTokens(await res.json());
}

let refreshing: Promise<boolean> | null = null;

export function refreshAccess(): Promise<boolean> {
  refreshing ??= (async () => {
    const t = getTokens();
    if (!t) return false;
    const res = await fetch(apiUrl("/api/auth/refresh/"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh: t.refresh }),
    });
    if (!res.ok) {
      setTokens(null);
      return false;
    }
    const data = await res.json();
    setTokens({ access: data.access, refresh: data.refresh || t.refresh });
    return true;
  })().finally(() => {
    refreshing = null;
  });
  return refreshing;
}

export async function api<T = unknown>(path: string, init: RequestInit = {}, retry = true): Promise<T> {
  const t = getTokens();
  const res = await fetch(apiUrl(path), {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(t ? { Authorization: `Bearer ${t.access}` } : {}),
      ...init.headers,
    },
  });
  if (res.status === 401 && retry && (await refreshAccess())) return api(path, init, false);
  if (res.status === 401) {
    if (t) logout(); // sesión expirada: redirigir al login
    throw new Error("HTTP 401"); // sin tokens: hooks muestran demo data
  }
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json() as Promise<T>;
}
