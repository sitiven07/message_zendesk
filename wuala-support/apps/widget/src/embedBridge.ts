/**
 * Puente iframe ↔ página anfitriona (protocolo postMessage v1, BR-EM-01..03).
 *
 * - Emite a la página: ready, unread, close. Nunca con destino "*": solo al origen anfitrión,
 *   y solo si ese origen está publicado.
 * - Acepta de la página: open, close, identify (solo de un origen publicado y de window.parent);
 *   preview:config solo en modo vista previa y desde el origen de la consola.
 */

export const SOURCE = "wuala-support";
export type EmbedType = "ready" | "unread" | "close" | "open" | "identify" | "preview:config";

export interface EmbedMessage {
  source: typeof SOURCE;
  v: 1;
  type: EmbedType;
  data: Record<string, unknown>;
}

export interface BridgeContext {
  hostOrigin: string;
  origins: string[];
  preview: boolean;
  consoleOrigin: string;
}

const FROM_PAGE: EmbedType[] = ["open", "close", "identify"];

export function isEmbedMessage(data: unknown): data is EmbedMessage {
  if (!data || typeof data !== "object") return false;
  const m = data as Partial<EmbedMessage>;
  return m.source === SOURCE && m.v === 1 && typeof m.type === "string";
}

/** `scheme://host[:puerto]` normalizado, o null. */
export function normalizeOrigin(raw: string): string | null {
  try {
    const url = new URL(raw);
    if (url.protocol !== "https:" && url.protocol !== "http:") return null;
    return url.origin;
  } catch {
    return null;
  }
}

/** Misma regla que el backend: exactos o `scheme://*.dominio` (solo subdominios). */
export function originMatches(origin: string, allowed: string[]): boolean {
  const concrete = normalizeOrigin(origin);
  if (!concrete) return false;
  const url = new URL(concrete);
  return allowed.some((item) => {
    if (item === concrete) return true;
    const wildcard = /^(https?):\/\/\*\.([^/:]+)(?::(\d+))?$/.exec(item);
    if (!wildcard) return false;
    const [, scheme, base, port = ""] = wildcard;
    return (
      url.protocol === `${scheme}:` &&
      url.port === port &&
      url.hostname.endsWith(`.${base}`) &&
      url.hostname.length > base.length + 1
    );
  });
}

/** Origen de la página anfitriona: ancestorOrigins → referrer → parámetro `host` del iframe. */
export function detectHostOrigin(loc: Location, doc: Document): string {
  const ancestors = (loc as Location & { ancestorOrigins?: DOMStringList }).ancestorOrigins;
  if (ancestors && ancestors.length > 0) return ancestors[0];
  const fromReferrer = doc.referrer ? normalizeOrigin(doc.referrer) : null;
  if (fromReferrer) return fromReferrer;
  const param = new URLSearchParams(loc.search).get("host");
  return (param && normalizeOrigin(param)) || "";
}

/** ¿Se acepta este mensaje de la página? Devuelve el mensaje o null. */
export function acceptFromPage(
  event: Pick<MessageEvent, "data" | "origin" | "source">,
  parent: unknown,
  ctx: BridgeContext,
): EmbedMessage | null {
  if (event.source !== parent || !isEmbedMessage(event.data)) return null;
  const msg = event.data;
  if (msg.type === "preview:config") {
    return ctx.preview && ctx.consoleOrigin !== "" && event.origin === ctx.consoleOrigin ? msg : null;
  }
  if (!FROM_PAGE.includes(msg.type)) return null;
  return event.origin === ctx.hostOrigin && originMatches(event.origin, ctx.origins) ? msg : null;
}

export interface Bridge {
  emit: (type: "ready" | "unread" | "close", data?: Record<string, unknown>) => boolean;
  dispose: () => void;
}

export function createBridge(win: Window, ctx: BridgeContext, onMessage: (msg: EmbedMessage) => void): Bridge {
  const parent = win.parent;
  const embedded = parent !== win;
  const target = ctx.preview && ctx.consoleOrigin ? ctx.consoleOrigin : ctx.hostOrigin;
  const targetOk = embedded && target !== "" && (target === ctx.consoleOrigin || originMatches(target, ctx.origins));

  const listener = (event: MessageEvent) => {
    const msg = acceptFromPage(event, parent, ctx);
    if (msg) onMessage(msg);
  };
  win.addEventListener("message", listener);

  return {
    emit(type, data = {}) {
      if (!targetOk) return false;
      parent.postMessage({ source: SOURCE, v: 1, type, data }, target);
      return true;
    },
    dispose() {
      win.removeEventListener("message", listener);
    },
  };
}
