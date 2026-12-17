import { http, HttpResponse } from "msw";
import { setupServer } from "msw/node";
import { afterAll, afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { api, getTokens, login, refreshAccess } from "./api";

const BASE = "http://api.test";
const server = setupServer();
const KEY = "wuala-desk-auth";
const setTokens = (t: unknown) => localStorage.setItem(KEY, JSON.stringify(t));

beforeAll(() => server.listen({ onUnhandledRequest: "error" }));
beforeEach(() => {
  vi.stubEnv("VITE_API_URL", BASE);
  localStorage.clear();
});
afterEach(() => {
  server.resetHandlers();
  vi.unstubAllEnvs();
});
afterAll(() => server.close());

describe("tokens", () => {
  it("getTokens tolera almacenamiento corrupto", () => {
    localStorage.setItem(KEY, "{roto");
    expect(getTokens()).toBeNull();
    expect(getTokens.length).toBe(0);
  });
});

describe("login", () => {
  it("guarda los tokens si las credenciales son válidas", async () => {
    server.use(http.post(`${BASE}/api/auth/token/`, () => HttpResponse.json({ access: "a", refresh: "r" })));
    await login("ana", "x");
    expect(getTokens()).toEqual({ access: "a", refresh: "r" });
  });

  it("falla con mensaje claro si no", async () => {
    server.use(http.post(`${BASE}/api/auth/token/`, () => new HttpResponse(null, { status: 401 })));
    await expect(login("ana", "mala")).rejects.toThrow("Usuario o contraseña incorrectos");
  });
});

describe("api", () => {
  it("200 con Authorization", async () => {
    setTokens({ access: "a1", refresh: "r1" });
    server.use(
      http.get(`${BASE}/api/x/`, ({ request }) => HttpResponse.json({ auth: request.headers.get("Authorization") })),
    );
    await expect(api("/api/x/")).resolves.toEqual({ auth: "Bearer a1" });
  });

  it("sin sesión no envía Authorization", async () => {
    server.use(
      http.get(`${BASE}/api/x/`, ({ request }) => HttpResponse.json({ auth: request.headers.get("Authorization") })),
    );
    await expect(api("/api/x/")).resolves.toEqual({ auth: null });
  });

  it("400 y 500 lanzan error con el estado", async () => {
    server.use(http.get(`${BASE}/api/bad/`, () => HttpResponse.json({ limit: ["x"] }, { status: 400 })));
    server.use(http.get(`${BASE}/api/boom/`, () => new HttpResponse("x", { status: 500 })));
    await expect(api("/api/bad/")).rejects.toThrow("HTTP 400");
    await expect(api("/api/boom/")).rejects.toThrow("HTTP 500");
  });

  it("payload corrupto lanza error", async () => {
    server.use(http.get(`${BASE}/api/x/`, () => new HttpResponse("<html>", { status: 200 })));
    await expect(api("/api/x/")).rejects.toThrow();
  });

  it("401 → renueva el token una sola vez y reintenta", async () => {
    setTokens({ access: "viejo", refresh: "r1" });
    let refreshes = 0;
    server.use(
      http.post(`${BASE}/api/auth/refresh/`, async ({ request }) => {
        refreshes++;
        expect(await request.json()).toEqual({ refresh: "r1" });
        return HttpResponse.json({ access: "nuevo" });
      }),
      http.get(`${BASE}/api/x/`, ({ request }) =>
        request.headers.get("Authorization") === "Bearer nuevo"
          ? HttpResponse.json({ ok: true })
          : new HttpResponse(null, { status: 401 }),
      ),
    );
    const [a, b] = await Promise.all([api("/api/x/"), api("/api/x/")]);
    expect(a).toEqual({ ok: true });
    expect(b).toEqual({ ok: true });
    expect(refreshes).toBe(1);
    expect(getTokens()).toEqual({ access: "nuevo", refresh: "r1" });
  });

  it("refresh rotado guarda el nuevo refresh", async () => {
    setTokens({ access: "a", refresh: "r1" });
    server.use(http.post(`${BASE}/api/auth/refresh/`, () => HttpResponse.json({ access: "a2", refresh: "r2" })));
    await expect(refreshAccess()).resolves.toBe(true);
    expect(getTokens()).toEqual({ access: "a2", refresh: "r2" });
  });

  it("401 con refresh fallido cierra la sesión", async () => {
    setTokens({ access: "viejo", refresh: "vencido" });
    server.use(
      http.post(`${BASE}/api/auth/refresh/`, () => new HttpResponse(null, { status: 401 })),
      http.get(`${BASE}/api/x/`, () => new HttpResponse(null, { status: 401 })),
    );
    await expect(api("/api/x/")).rejects.toThrow("HTTP 401");
    expect(getTokens()).toBeNull();
  });

  it("refresh sin tokens devuelve false sin llamar a la red", async () => {
    await expect(refreshAccess()).resolves.toBe(false);
  });
});
