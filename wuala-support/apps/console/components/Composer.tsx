"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import { api } from "../lib/api";
import { useDesk } from "../lib/useDesk";

interface Macro {
  id: number;
  title: string;
  shortcut: string;
  body: string;
}

let macrosCache: Promise<Macro[]> | null = null;

export function Composer({
  conversationId,
  canReply,
  onError,
}: {
  conversationId: number;
  canReply: boolean;
  onError: (e: string) => void;
}) {
  const { actions } = useDesk();
  const [text, setText] = useState("");
  const [internal, setInternal] = useState(!canReply);
  const [macros, setMacros] = useState<Macro[]>([]);
  const typingAt = useRef(0);
  const stopTimer = useRef<ReturnType<typeof setTimeout>>();

  useEffect(() => {
    macrosCache ??= api<Macro[]>("/api/canned-responses/").catch(() => []);
    macrosCache.then(setMacros);
  }, []);
  useEffect(() => setInternal(!canReply), [canReply, conversationId]);

  const macroQuery = text.startsWith("/") ? text.slice(1).toLowerCase() : null;
  const suggestions = useMemo(
    () =>
      macroQuery == null
        ? []
        : macros.filter(
            (m) => m.shortcut.includes(macroQuery) || m.title.toLowerCase().includes(macroQuery),
          ),
    [macroQuery, macros],
  );

  function submit() {
    const body = text.trim();
    if (!body) return;
    actions.send(conversationId, body, internal).catch((e: Error) => onError(e.message));
    setText("");
    actions.typing(conversationId, false);
  }

  function onType(value: string) {
    setText(value);
    if (internal) return;
    const now = Date.now();
    if (now - typingAt.current > 2500) {
      actions.typing(conversationId, true);
      typingAt.current = now;
    }
    clearTimeout(stopTimer.current);
    stopTimer.current = setTimeout(() => {
      actions.typing(conversationId, false);
      typingAt.current = 0;
    }, 3000);
  }

  return (
    <div className={`composer${internal ? " is-internal" : ""}`}>
      {suggestions.length > 0 && (
        <div className="macros">
          {suggestions.map((m) => (
            <button key={m.id} onClick={() => setText(m.body)}>
              <b>/{m.shortcut}</b> {m.title}
            </button>
          ))}
        </div>
      )}
      <div className="composer-mode">
        <button
          className={!internal ? "active" : ""}
          disabled={!canReply}
          onClick={() => setInternal(false)}
        >
          Respuesta pública
        </button>
        <button className={internal ? "active" : ""} onClick={() => setInternal(true)}>
          Nota interna
        </button>
        <span className="muted small">/ para macros · Enter envía · Shift+Enter nueva línea</span>
      </div>
      <div className="composer-box">
        <textarea
          rows={3}
          value={text}
          placeholder={internal ? "Nota visible solo para agentes…" : "Responder al cliente…"}
          onChange={(e) => onType(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              submit();
            }
          }}
        />
        <button className="btn primary" onClick={submit} disabled={!text.trim()}>
          Enviar
        </button>
      </div>
    </div>
  );
}
