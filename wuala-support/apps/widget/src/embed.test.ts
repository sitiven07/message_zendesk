import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import source from "../public/embed.js?raw";

const BASE = "https://soporte.wuala.com";
const KEY = "wk_abcdefghijklmnop";
const CONFIG = {
  key: KEY,
  version: 3,
  theme: {
    primary: "#0d7a43",
    on_primary: "#ffffff",
    text: "#17212b",
    background: "#ffffff",
    radius: 16,
    position: "bottom-left",
    launcher_icon: "help",
  },
  texts: { title: "Soporte", greeting: "Hola", launcher_label: "Abrir soporte" },
  avatar_url: "",
};

type Api = {
  loaded: boolean;
  open(): void;
  close(): void;
  identify(d: unknown): void;
  on(e: string, f: (x?: unknown) => void): void;
};
let shadow: ShadowRoot | null = null;

function install(key = KEY) {
  const s = document.createElement("script");
  s.src = `${BASE}/embed.js`;
  s.setAttribute("data-widget", key);
  document.body.appendChild(s);
  new Function(source)();
  return (window as unknown as { WualaSupport: Api }).WualaSupport;
}

const flush = () => new Promise((r) => setTimeout(r, 0));
const $ = (sel: string) => shadow!.querySelector(sel) as HTMLElement;

function frameWindow() {
  const frame = shadow!.querySelector("iframe")!;
  const post = vi.fn();
  Object.defineProperty(frame, "contentWindow", { value: { postMessage: post }, configurable: true });
  return { frame, post, win: frame.contentWindow };
}

function fromFrame(win: unknown, type: string, data = {}, origin = BASE) {
  window.dispatchEvent(
    new MessageEvent("message", { data: { source: "wuala-support", v: 1, type, data }, origin, source: win as Window }),
  );
}

beforeEach(() => {
  document.body.innerHTML = "";
  localStorage.clear();
  delete (window as unknown as { WualaSupport?: Api }).WualaSupport;
  const original = Element.prototype.attachShadow;
  vi.spyOn(Element.prototype, "attachShadow").mockImplementation(function (this: Element) {
    shadow = original.call(this, { mode: "open" });
    return shadow;
  });
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(JSON.stringify(CONFIG), { status: 200 })),
  );
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  shadow = null;
});

describe("embed.js", () => {
  it("clave inválida: avisa y no pide configuración", () => {
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    install("malo");
    expect(warn).toHaveBeenCalled();
    expect(fetch).not.toHaveBeenCalled();
  });

  it("no se carga dos veces", async () => {
    const api = install();
    install();
    await flush();
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(api.loaded).toBe(true);
  });

  it("configuración no disponible: sin lanzador", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response("{}", { status: 404 })),
    );
    const warn = vi.spyOn(console, "warn").mockImplementation(() => {});
    install();
    await flush();
    await flush();
    expect(shadow).toBeNull();
    expect(warn).toHaveBeenCalled();
  });

  it("lanzador accesible; el iframe se crea al primer clic con sandbox", async () => {
    install();
    await flush();
    await flush();
    expect(fetch).toHaveBeenCalledWith(`${BASE}/api/v1/widget/${KEY}/config`, { credentials: "omit" });
    const btn = $("button.l");
    expect(btn.getAttribute("aria-label")).toBe("Abrir soporte");
    expect(shadow!.querySelector("style")!.textContent).toContain("left:24px");
    expect(shadow!.querySelector("iframe")).toBeNull();
    btn.click();
    const frame = shadow!.querySelector("iframe")!;
    expect(frame.src).toBe(`${BASE}/embed/frame/${KEY}/?host=${encodeURIComponent(location.origin)}`);
    expect(frame.getAttribute("sandbox")).toBe("allow-scripts allow-same-origin allow-forms allow-popups");
    expect(btn.getAttribute("aria-expanded")).toBe("true");
    expect(localStorage.getItem(`ws:${KEY}:open`)).toBe("1");
    btn.click();
    expect(($(".p") as HTMLElement).hidden).toBe(true);
    expect(localStorage.getItem(`ws:${KEY}:open`)).toBeNull();
  });

  it("puente: solo acepta su iframe y su origen; identify se encola hasta ready", async () => {
    const api = install();
    await flush();
    await flush();
    const events: string[] = [];
    api.on("open", () => events.push("open"));
    api.on("unread", (n) => events.push(`unread:${n}`));
    api.on("close", () => {
      throw new Error("handler roto");
    });
    api.identify({ name: "Laura", email: 5, extra: "x" });
    api.open();
    const { post, win } = frameWindow();
    fromFrame(win, "ready", {}, "https://evil.com"); // otro origen: ignorado
    fromFrame({}, "ready"); // otra fuente: ignorado
    expect(post).not.toHaveBeenCalled();
    fromFrame(win, "ready");
    expect(post).toHaveBeenCalledWith(
      { source: "wuala-support", v: 1, type: "identify", data: { name: "Laura" } },
      BASE,
    );
    expect(post).toHaveBeenCalledWith({ source: "wuala-support", v: 1, type: "open", data: {} }, BASE);
    vi.spyOn(console, "warn").mockImplementation(() => {});
    fromFrame(win, "close");
    expect(($(".p") as HTMLElement).hidden).toBe(true);
    fromFrame(win, "unread", { count: 12 });
    expect($(".b").textContent).toBe("9+");
    expect($(".b").hidden).toBe(false);
    window.dispatchEvent(new MessageEvent("message", { data: "basura", origin: BASE, source: win as Window }));
    api.identify({ name: "Ana" });
    expect(post).toHaveBeenLastCalledWith(
      { source: "wuala-support", v: 1, type: "identify", data: { name: "Ana" } },
      BASE,
    );
    api.open();
    expect($(".b").hidden).toBe(true);
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    expect(($(".p") as HTMLElement).hidden).toBe(true);
    expect(events).toEqual(["open", "unread:12", "open"]);
  });

  it("restaura el estado abierto y tolera almacenamiento bloqueado", async () => {
    localStorage.setItem(`ws:${KEY}:open`, "1");
    install();
    await flush();
    await flush();
    expect(shadow!.querySelector("iframe")).not.toBeNull();
    vi.spyOn(Storage.prototype, "removeItem").mockImplementation(() => {
      throw new Error("bloqueado");
    });
    $("button.l").click();
    expect(($(".p") as HTMLElement).hidden).toBe(true);
  });

  it("almacenamiento bloqueado al iniciar", async () => {
    vi.spyOn(Storage.prototype, "getItem").mockImplementation(() => {
      throw new Error("bloqueado");
    });
    install();
    await flush();
    await flush();
    expect(shadow!.querySelector("iframe")).toBeNull();
  });
});
