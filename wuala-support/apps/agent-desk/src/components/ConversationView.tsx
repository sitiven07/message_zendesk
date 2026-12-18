import type { Message } from "@wuala/support-sdk";
import { useEffect, useRef, useState } from "react";
import { useDesk } from "../useDesk";
import { Composer } from "./Composer";
import { STATUS_LABEL, time } from "./format";

export function ConversationView() {
  const { state, actions } = useDesk();
  const id = state.selectedId;
  const conv = id ? state.conversations[id] : null;
  const messages = (id && state.messages[id]) || [];
  const typing = id ? state.typing[id] : null;
  const listRef = useRef<HTMLDivElement>(null);
  const [error, setError] = useState<string | null>(null);
  const [transferOpen, setTransferOpen] = useState(false);

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight });
  }, [messages.length, id, typing]);
  useEffect(() => setError(null), [id]);

  if (!conv || !id) {
    return (
      <section className="thread empty-state">
        <div>
          <h2>Selecciona una conversación</h2>
          <p>
            Los casos escalados por el bot llegan a la cola y se asignan automáticamente al agente disponible con menos
            carga.
          </p>
        </div>
      </section>
    );
  }

  const mine = conv.assigned_agent?.id === state.me?.id;
  const run = (p: Promise<unknown>) => p.catch((e) => setError(e.message));

  return (
    <section className="thread">
      <header className="thread-head">
        <div>
          <h2>
            {conv.customer?.name} <span className="muted">#{conv.id}</span>
          </h2>
          <div className="muted small">
            <span className={`pill ${conv.status}`}>{STATUS_LABEL[conv.status]}</span> {conv.category} › {conv.topic} ·
            Nivel {conv.required_level}
            {conv.assigned_agent && !mine && ` · Atiende ${conv.assigned_agent.name}`}
          </div>
        </div>
        <div className="actions">
          {(conv.status === "queued" || conv.status === "bot") && (
            <button className="btn primary" onClick={() => run(actions.accept(id))}>
              Tomar caso
            </button>
          )}
          {conv.status === "assigned" && (mine || state.me?.is_supervisor) && (
            <>
              <button className="btn" onClick={() => setTransferOpen(true)}>
                Transferir
              </button>
              <button className="btn danger" onClick={() => run(actions.close(id))}>
                Cerrar
              </button>
              <button className="btn success" onClick={() => run(actions.resolve(id))}>
                Resolver
              </button>
            </>
          )}
          {conv.status === "bot" && state.me?.is_supervisor && (
            <button className="btn danger" onClick={() => run(actions.close(id))}>
              Cerrar
            </button>
          )}
        </div>
      </header>

      {error && (
        <div className="error banner" onClick={() => setError(null)}>
          {error}
        </div>
      )}

      <div className="messages" ref={listRef}>
        {!state.loaded[id] && <div className="muted center">Cargando…</div>}
        {messages.map((m) => (
          <Row key={m.pending || m.failed ? m.client_msg_id! : m.id} m={m} />
        ))}
        {typing && (
          <div className="typing">
            {typing.role === "customer" ? "El cliente está escribiendo…" : `${typing.name} está escribiendo…`}
          </div>
        )}
      </div>

      {conv.status === "closed" ? (
        <div className="closed-note">Conversación cerrada{conv.csat ? ` · CSAT ${"★".repeat(conv.csat)}` : ""}</div>
      ) : (
        <Composer
          conversationId={id}
          canReply={mine || conv.status === "queued" || !!state.me?.is_supervisor}
          onError={setError}
        />
      )}

      {transferOpen && <TransferDialog id={id} onClose={() => setTransferOpen(false)} onError={setError} />}
    </section>
  );
}

function Row({ m }: { m: Message }) {
  if (m.sender_type === "system") {
    return <div className={`sys ${m.visibility === "internal" ? "internal" : ""}`}>{m.body}</div>;
  }
  const side = m.sender_type === "customer" ? "left" : "right";
  const internal = m.visibility === "internal";
  return (
    <div className={`row ${side}`}>
      <div className={`bubble ${m.sender_type} ${internal ? "internal" : ""}`}>
        <div className="author">
          {m.sender_type === "customer" ? "Cliente" : m.sender_type === "bot" ? "Bot" : m.agent_name}
          {internal && " · nota interna"}
        </div>
        <div className="body">{m.body}</div>
        {m.payload.options && (
          <div className="opts">
            {m.payload.options.map((o) => (
              <span key={o.value}>{o.label}</span>
            ))}
          </div>
        )}
        {m.payload.source?.title && <div className="source">📚 {m.payload.source.title}</div>}
        <div className="meta">{m.failed ? "⚠ No enviado" : m.pending ? "Enviando…" : time(m.created_at)}</div>
      </div>
    </div>
  );
}

function TransferDialog({ id, onClose, onError }: { id: number; onClose: () => void; onError: (e: string) => void }) {
  const { state, actions } = useDesk();
  const [target, setTarget] = useState("level:3");
  const [note, setNote] = useState("");
  const others = state.agents.filter((a) => a.id !== state.me?.id && a.status !== "offline");
  return (
    <div className="modal-bg" onClick={onClose}>
      <form
        className="modal"
        onClick={(e) => e.stopPropagation()}
        onSubmit={async (e) => {
          e.preventDefault();
          const [kind, value] = target.split(":");
          try {
            await actions.transfer(id, kind === "agent" ? { to_agent_id: +value } : { to_level: +value }, note);
            onClose();
          } catch (err) {
            onError((err as Error).message);
          }
        }}
      >
        <h3>Transferir caso #{id}</h3>
        <label>
          Destino
          <select value={target} onChange={(e) => setTarget(e.target.value)}>
            <optgroup label="Cola por nivel">
              <option value="level:2">Cola nivel 2</option>
              <option value="level:3">Cola nivel 3</option>
            </optgroup>
            {others.length > 0 && (
              <optgroup label="Agente">
                {others.map((a) => (
                  <option key={a.id} value={`agent:${a.id}`}>
                    {a.name} (N{a.level} · {a.status === "online" ? "disponible" : "ausente"})
                  </option>
                ))}
              </optgroup>
            )}
          </select>
        </label>
        <label>
          Nota interna (opcional)
          <textarea rows={3} value={note} onChange={(e) => setNote(e.target.value)} />
        </label>
        <div className="modal-actions">
          <button type="button" className="btn ghost" onClick={onClose}>
            Cancelar
          </button>
          <button className="btn primary">Transferir</button>
        </div>
      </form>
    </div>
  );
}
