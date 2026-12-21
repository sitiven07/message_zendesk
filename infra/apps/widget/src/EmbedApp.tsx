import type { Message } from "@wuala/support-sdk";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { StartForm } from "./App";
import { Chat } from "./Chat";
import { type Bridge, type EmbedMessage, createBridge, detectHostOrigin } from "./embedBridge";
import { type Identity, type Session, identify, loadSession, saveSession, startSession } from "./session";
import { DEFAULT_TEXTS, type PublicConfig, applyTheme } from "./theme";

export interface Boot {
  key: string;
  version: number;
  config: PublicConfig;
  origins: string[];
  preview: boolean;
  console_origin: string;
}

/** Widget instalable (modo con clave, FR-08): corre dentro del iframe /embed/frame/<key>/. */
export function EmbedApp({ boot }: { boot: Boot }) {
  const [config, setConfig] = useState<PublicConfig>(boot.config);
  const [session, setSession] = useState<Session | null>(() => loadSession(boot.key));
  const [identity, setIdentity] = useState<Identity>({});
  const [open, setOpen] = useState(true);
  const unread = useRef(0);
  const bridge = useRef<Bridge | null>(null);
  const embedded = window.parent !== window;
  const hostOrigin = useMemo(() => detectHostOrigin(location, document), []);
  const texts = { ...DEFAULT_TEXTS, ...config.texts };

  useEffect(() => {
    applyTheme(document.documentElement, config.theme);
  }, [config.theme]);

  const onPageMessage = useCallback(
    (msg: EmbedMessage) => {
      if (msg.type === "open") {
        unread.current = 0;
        setOpen(true);
      } else if (msg.type === "close") {
        setOpen(false);
      } else if (msg.type === "identify") {
        const data = msg.data as Identity;
        const clean: Identity = {};
        for (const k of ["name", "email", "external_id"] as const) {
          if (typeof data[k] === "string") clean[k] = data[k]!.slice(0, 120);
        }
        setIdentity(clean);
      } else if (msg.type === "preview:config") {
        setConfig((prev) => ({ ...prev, ...(msg.data as Partial<PublicConfig>) }));
      }
    },
    [setConfig],
  );

  useEffect(() => {
    const b = createBridge(
      window,
      { hostOrigin, origins: boot.origins, preview: boot.preview, consoleOrigin: boot.console_origin },
      onPageMessage,
    );
    bridge.current = b;
    b.emit("ready", { version: boot.version });
    return () => b.dispose();
  }, [boot, hostOrigin, onPageMessage]);

  // identify con sesión abierta → se guarda en el servidor (no verificado).
  useEffect(() => {
    if (session && Object.keys(identity).length) void identify(session.token, identity);
  }, [session, identity]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") bridge.current?.emit("close");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const onIncoming = useCallback(
    (_m: Message) => {
      if (open) return;
      unread.current += 1;
      bridge.current?.emit("unread", { count: unread.current });
    },
    [open],
  );

  if (!embedded && !boot.preview) {
    return (
      <div className="ws-panel ws-embedded">
        <div className="ws-ended">
          <p>Este chat solo funciona instalado en un sitio autorizado.</p>
        </div>
      </div>
    );
  }

  return (
    <div className="ws-panel ws-embedded" role="dialog" aria-label={texts.title}>
      <header className="ws-header">
        {config.avatar_url ? (
          <img className="ws-avatar" src={config.avatar_url} alt="" />
        ) : (
          <div className="ws-avatar">{texts.title.charAt(0).toUpperCase()}</div>
        )}
        <div>
          <strong>{texts.title}</strong>
          <span>{texts.greeting}</span>
        </div>
        <button className="ws-icon" onClick={() => bridge.current?.emit("close")} aria-label="Cerrar">
          ✕
        </button>
      </header>
      {session ? (
        <Chat
          key={session.token}
          session={session}
          onIncoming={onIncoming}
          onNewConversation={() => {
            saveSession(null, boot.key);
            setSession(null);
          }}
        />
      ) : (
        <StartForm
          key={JSON.stringify(identity)}
          initial={{ name: identity.name || "", email: identity.email || "", external_id: identity.external_id || "" }}
          start={(form) => startSession(form, undefined, { widgetKey: boot.key, hostOrigin })}
          onStarted={(s) => {
            saveSession(s, boot.key);
            setSession(s);
          }}
        />
      )}
    </div>
  );
}
