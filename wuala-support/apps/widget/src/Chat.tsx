import type { Message } from "@wuala/support-sdk";
import { useEffect, useMemo, useRef, useState } from "react";
import type { Session } from "./session";
import { useChat } from "./useChat";

const STATUS_TEXT: Record<string, string> = {
  bot: "Asistente virtual",
  queued: "Esperando a un asesor…",
  assigned: "Hablando con un asesor",
  resolved: "Caso resuelto",
  closed: "Conversación finalizada",
};

export function Chat({
  session,
  onNewConversation,
  onIncoming,
}: {
  session: Session;
  onNewConversation: () => void;
  /** U2: aviso de mensajes nuevos del bot o del asesor (no leídos del widget instalable). */
  onIncoming?: (m: Message) => void;
}) {
  const { messages, conversation, typing, state, error, send, retry, notifyTyping } = useChat(
    session.token,
    session.conversation_id,
  );
  const [text, setText] = useState("");
  const listRef = useRef<HTMLDivElement>(null);
  const seen = useRef<number | null>(null);

  useEffect(() => {
    const last = messages[messages.length - 1];
    if (!last || last.pending) return;
    if (seen.current === null) {
      seen.current = messages.length; // el historial inicial no cuenta como no leído
      return;
    }
    if (messages.length > seen.current && last.sender_type !== "customer") onIncoming?.(last);
    seen.current = messages.length;
  }, [messages, onIncoming]);

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: "smooth" });
  }, [messages.length, typing]);

  // Botones de respuesta rápida: solo si el último mensaje es del bot y trae opciones.
  const quickOptions = useMemo(() => {
    const last = messages[messages.length - 1];
    return last && last.sender_type === "bot" && last.payload.options ? last.payload.options : [];
  }, [messages]);

  if (state === "fatal") {
    return (
      <div className="ws-ended">
        <p>Tu sesión de chat expiró.</p>
        <button className="ws-primary" onClick={onNewConversation}>
          Iniciar una nueva conversación
        </button>
      </div>
    );
  }

  const closed = conversation?.status === "closed";

  return (
    <>
      <div className="ws-status">
        <span className={`dot dot-${conversation?.status || "bot"}`} />
        {conversation?.assigned_agent && conversation.status === "assigned"
          ? `Te atiende ${conversation.assigned_agent.name}`
          : STATUS_TEXT[conversation?.status || "bot"]}
        {state !== "open" && (
          <span className="ws-conn">{state === "connecting" ? "Conectando…" : "Reconectando…"}</span>
        )}
      </div>

      <div className="ws-messages" ref={listRef} aria-live="polite">
        {messages.map((m) => (
          <Bubble key={m.pending || m.failed ? m.client_msg_id! : m.id} m={m} onRetry={() => retry(m)} />
        ))}
        {typing && (
          <div className="ws-typing">
            <span />
            <span />
            <span />
            <em>{typing.name || "Escribiendo"}</em>
          </div>
        )}
      </div>

      {quickOptions.length > 0 && (
        <div className="ws-quick">
          {quickOptions.map((o) => (
            <button key={o.value} onClick={() => send(o.label, o.value)}>
              {o.label}
            </button>
          ))}
        </div>
      )}

      {error && <div className="ws-error ws-inline">{error}</div>}

      {closed ? (
        <div className="ws-ended">
          <button className="ws-primary" onClick={onNewConversation}>
            Nueva conversación
          </button>
        </div>
      ) : (
        <form
          className="ws-composer"
          onSubmit={(e) => {
            e.preventDefault();
            send(text);
            setText("");
          }}
        >
          <textarea
            rows={1}
            placeholder="Escribe tu mensaje…"
            value={text}
            maxLength={4000}
            onChange={(e) => {
              setText(e.target.value);
              notifyTyping();
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                send(text);
                setText("");
              }
            }}
          />
          <button className="ws-send" disabled={!text.trim()} aria-label="Enviar">
            ➤
          </button>
        </form>
      )}
    </>
  );
}

function Bubble({ m, onRetry }: { m: Message; onRetry: () => void }) {
  if (m.sender_type === "system") return <div className="ws-system">{m.body}</div>;
  const mine = m.sender_type === "customer";
  return (
    <div className={`ws-row ${mine ? "mine" : "theirs"}`}>
      <div className={`ws-bubble ws-${m.sender_type}`}>
        {!mine && <div className="ws-author">{m.sender_type === "agent" ? m.agent_name : "Wuala Bot"}</div>}
        <div className="ws-body">{m.body}</div>
        <div className="ws-meta">
          {m.failed ? (
            <button className="ws-retry" onClick={onRetry}>
              No enviado · Reintentar
            </button>
          ) : m.pending ? (
            "Enviando…"
          ) : (
            new Date(m.created_at).toLocaleTimeString("es-CO", { hour: "2-digit", minute: "2-digit" })
          )}
        </div>
      </div>
    </div>
  );
}
