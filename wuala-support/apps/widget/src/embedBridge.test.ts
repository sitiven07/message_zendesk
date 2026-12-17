import fc from "fast-check";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  type BridgeContext,
  acceptFromPage,
  createBridge,
  detectHostOrigin,
  isEmbedMessage,
  normalizeOrigin,
  originMatches,
} from "./embedBridge";

const HOST = "https://www.wuala.com";
const CTX: BridgeContext = {
  hostOrigin: HOST,
  origins: [HOST, "https://*.wuala.co"],
  preview: false,
  consoleOrigin: "",
};
const msg = (type: string, data = {}) => ({ source: "wuala-support", v: 1, type, data });

describe("originMatches", () => {
  it("exactos, comodín de subdominio y rechazos", () => {
    expect(originMatches(HOST, CTX.origins)).toBe(true);
    expect(originMatches("https://www.wuala.com/", CTX.origins)).toBe(true);
    expect(originMatches("https://tienda.wuala.co", CTX.origins)).toBe(true);
    expect(originMatches("https://a.b.wuala.co", CTX.origins)).toBe(true);
    expect(originMatches("https://wuala.co", CTX.origins)).toBe(false);
    expect(originMatches("https://xwuala.co", CTX.origins)).toBe(false);
    expect(originMatches("http://tienda.wuala.co", CTX.origins)).toBe(false);
    expect(originMatches("https://tienda.wuala.co:8443", CTX.origins)).toBe(false);
    expect(originMatches("https://a.wuala.co:8443", ["https://*.wuala.co:8443"])).toBe(true);
    expect(originMatches("no es url", CTX.origins)).toBe(false);
    expect(originMatches(HOST, ["*"])).toBe(false);
  });

  it("propiedad: un origen exacto coincide sii está en la lista", () => {
    const host = fc.stringMatching(/^[a-z]{1,6}\.[a-z]{2,3}$/);
    fc.assert(
      fc.property(host, fc.array(host, { maxLength: 4 }), (h, list) => {
        const allowed = list.map((x) => `https://${x}`);
        return originMatches(`https://${h}`, allowed) === allowed.includes(`https://${h}`);
      }),
    );
  });

  it("normalizeOrigin", () => {
    expect(normalizeOrigin("https://A.com/x?y")).toBe("https://a.com");
    expect(normalizeOrigin("javascript:alert(1)")).toBeNull();
    expect(normalizeOrigin("")).toBeNull();
  });
});

describe("mensajes", () => {
  it("isEmbedMessage", () => {
    expect(isEmbedMessage(msg("open"))).toBe(true);
    expect(isEmbedMessage({ ...msg("open"), v: 2 })).toBe(false);
    expect(isEmbedMessage({ ...msg("open"), source: "x" })).toBe(false);
    expect(isEmbedMessage(null)).toBe(false);
    expect(isEmbedMessage("open")).toBe(false);
    expect(isEmbedMessage({ source: "wuala-support", v: 1 })).toBe(false);
  });

  it("acceptFromPage valida fuente, origen y tipo", () => {
    const parent = {};
    const ev = (data: unknown, origin = HOST, source: unknown = parent) => ({ data, origin, source }) as MessageEvent;
    expect(acceptFromPage(ev(msg("open")), parent, CTX)?.type).toBe("open");
    expect(acceptFromPage(ev(msg("close")), parent, CTX)?.type).toBe("close");
    expect(acceptFromPage(ev(msg("identify", { name: "L" })), parent, CTX)?.data).toEqual({ name: "L" });
    expect(acceptFromPage(ev(msg("open"), "https://evil.com"), parent, CTX)).toBeNull();
    expect(acceptFromPage(ev(msg("open"), HOST, {}), parent, CTX)).toBeNull();
    expect(acceptFromPage(ev(msg("ready")), parent, CTX)).toBeNull();
    expect(acceptFromPage(ev({ type: "open" }), parent, CTX)).toBeNull();
    // el origen publicado pero distinto del anfitrión detectado no se acepta
    expect(acceptFromPage(ev(msg("open"), "https://tienda.wuala.co"), parent, CTX)).toBeNull();
  });

  it("preview:config solo en vista previa y desde la consola", () => {
    const parent = {};
    const consoleOrigin = "http://localhost:5174";
    const ev = (origin: string) =>
      ({ data: msg("preview:config", { texts: {} }), origin, source: parent }) as MessageEvent;
    expect(acceptFromPage(ev(consoleOrigin), parent, CTX)).toBeNull();
    const preview = { ...CTX, preview: true, consoleOrigin };
    expect(acceptFromPage(ev(consoleOrigin), parent, preview)?.type).toBe("preview:config");
    expect(acceptFromPage(ev(HOST), parent, preview)).toBeNull();
    expect(acceptFromPage(ev(""), parent, { ...preview, consoleOrigin: "" })).toBeNull();
  });
});

describe("detectHostOrigin", () => {
  const doc = (referrer: string) => ({ referrer }) as Document;
  it("ancestorOrigins, luego referrer, luego ?host=", () => {
    const withAncestors = { ancestorOrigins: [HOST], search: "" } as unknown as Location;
    expect(detectHostOrigin(withAncestors, doc(""))).toBe(HOST);
    const plain = { search: "?host=https%3A%2F%2Fh.com" } as Location;
    expect(detectHostOrigin(plain, doc("https://r.com/pagina"))).toBe("https://r.com");
    expect(detectHostOrigin(plain, doc(""))).toBe("https://h.com");
    expect(detectHostOrigin({ search: "?host=basura" } as Location, doc(""))).toBe("");
    expect(detectHostOrigin({ search: "" } as Location, doc(""))).toBe("");
    const empty = { ancestorOrigins: [], search: "" } as unknown as Location;
    expect(detectHostOrigin(empty, doc("no-url"))).toBe("");
  });
});

describe("createBridge", () => {
  afterEach(() => vi.restoreAllMocks());

  function fakeWindow(embedded = true) {
    const listeners: ((e: MessageEvent) => void)[] = [];
    const parent = { postMessage: vi.fn() };
    const win = {
      addEventListener: (_: string, fn: (e: MessageEvent) => void) => listeners.push(fn),
      removeEventListener: (_: string, fn: (e: MessageEvent) => void) => listeners.splice(listeners.indexOf(fn), 1),
    } as unknown as Window & { parent: typeof parent };
    (win as unknown as { parent: unknown }).parent = embedded ? parent : win;
    return { win, parent, listeners };
  }

  it("emite solo al anfitrión publicado y entrega los mensajes aceptados", () => {
    const { win, parent, listeners } = fakeWindow();
    const got: string[] = [];
    const bridge = createBridge(win, CTX, (m) => got.push(m.type));
    expect(bridge.emit("ready", { version: 1 })).toBe(true);
    expect(parent.postMessage).toHaveBeenCalledWith(msg("ready", { version: 1 }), HOST);
    expect(bridge.emit("close")).toBe(true);
    listeners[0]({ data: msg("open"), origin: HOST, source: parent } as unknown as MessageEvent);
    listeners[0]({ data: msg("open"), origin: "https://evil.com", source: parent } as unknown as MessageEvent);
    expect(got).toEqual(["open"]);
    bridge.dispose();
    expect(listeners).toHaveLength(0);
  });

  it("no emite si no está embebido o el anfitrión no está publicado", () => {
    const notEmbedded = fakeWindow(false);
    expect(createBridge(notEmbedded.win, CTX, () => {}).emit("ready")).toBe(false);
    const foreign = fakeWindow();
    expect(createBridge(foreign.win, { ...CTX, hostOrigin: "https://evil.com" }, () => {}).emit("ready")).toBe(false);
    expect(createBridge(foreign.win, { ...CTX, hostOrigin: "" }, () => {}).emit("ready")).toBe(false);
    expect(foreign.parent.postMessage).not.toHaveBeenCalled();
  });

  it("en vista previa emite a la consola", () => {
    const { win, parent } = fakeWindow();
    const preview = { ...CTX, preview: true, consoleOrigin: "http://localhost:5174", hostOrigin: "" };
    expect(createBridge(win, preview, () => {}).emit("ready")).toBe(true);
    expect(parent.postMessage).toHaveBeenCalledWith(msg("ready"), "http://localhost:5174");
  });
});
