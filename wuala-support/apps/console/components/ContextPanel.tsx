"use client";
import type { Correction, TimelineEvent } from "@wuala/support-sdk";
import { useState } from "react";
import { useDesk } from "../lib/useDesk";
import { time } from "../lib/format";

const CORRECTION_LABEL: Record<string, string> = {
  proposed: "Pendiente de aprobación",
  approved: "Aprobada · en cola",
  running: "Ejecutando…",
  executed: "Ejecutada",
  failed: "Falló",
  rejected: "Rechazada",
};

export function ContextPanel() {
  const { state } = useDesk();
  const id = state.selectedId;
  const conv = id ? state.conversations[id] : null;
  if (!conv || !id) return <aside className="context" />;
  const corrections = state.corrections[id] || [];
  const events = state.events[id] || [];
  const ctx = conv.context || {};

  return (
    <aside className="context">
      <section>
        <h4>Cliente</h4>
        <dl>
          <dt>Nombre</dt>
          <dd>{conv.customer?.name}</dd>
          {conv.customer?.email && (
            <>
              <dt>Correo</dt>
              <dd>{conv.customer.email}</dd>
            </>
          )}
          {conv.customer?.phone && (
            <>
              <dt>Celular</dt>
              <dd>{conv.customer.phone}</dd>
            </>
          )}
          {conv.customer?.external_id && (
            <>
              <dt>ID wualer</dt>
              <dd>{conv.customer.external_id}</dd>
            </>
          )}
        </dl>
      </section>

      <section>
        <h4>Caso</h4>
        <dl>
          <dt>Opción</dt>
          <dd>{conv.category || "—"}</dd>
          <dt>Tema</dt>
          <dd>{conv.topic || "—"}</dd>
          {"order_id" in ctx && (
            <>
              <dt>Pedido</dt>
              <dd>
                <code>{String(ctx.order_id)}</code>
              </dd>
            </>
          )}
          {"slot" in ctx && (
            <>
              <dt>Franja</dt>
              <dd>{String(ctx.slot)}</dd>
            </>
          )}
          <dt>Intentos bot</dt>
          <dd>{conv.attempts}</dd>
          {conv.escalation_reason && (
            <>
              <dt>Escalado por</dt>
              <dd>{conv.escalation_reason}</dd>
            </>
          )}
        </dl>
      </section>

      {corrections.length > 0 && (
        <section>
          <h4>Correcciones en Wuala</h4>
          {corrections.map((c) => (
            <CorrectionCard
              key={c.id}
              c={c}
              canDecide={conv.assigned_agent?.id === state.me?.id || !!state.me?.is_supervisor}
            />
          ))}
        </section>
      )}

      <section>
        <h4>Línea de tiempo</h4>
        <ol className="timeline">
          {events.map((e) => (
            <li key={e.id} className={e.data.ok === false ? "bad" : ""}>
              <span className="tl-time">{time(e.created_at)}</span>
              <span className="tl-text">{describe(e)}</span>
            </li>
          ))}
        </ol>
      </section>
    </aside>
  );
}

function CorrectionCard({ c, canDecide }: { c: Correction; canDecide: boolean }) {
  const { actions } = useDesk();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const act = async (p: Promise<unknown>) => {
    setBusy(true);
    setErr(null);
    try {
      await p;
    } catch (e) {
      setErr((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className={`correction ${c.status}`}>
      <div className="correction-head">
        <strong>{c.rule}</strong>
        <span className={`pill ${c.status}`}>{CORRECTION_LABEL[c.status]}</span>
      </div>
      <div className="small">
        <code>{c.operation_id}</code> {JSON.stringify({ ...c.params, ...c.body })}
      </div>
      <details>
        <summary className="small">Datos validados</summary>
        <pre>{JSON.stringify(c.facts, null, 2)}</pre>
      </details>
      {c.error && <div className="error small">{c.error}</div>}
      {c.decided_by && <div className="muted small">Decidió: {c.decided_by}</div>}
      {c.status === "proposed" && canDecide && (
        <div className="correction-actions">
          <button className="btn success" disabled={busy} onClick={() => act(actions.approve(c.id))}>
            Aprobar y ejecutar
          </button>
          <button
            className="btn ghost"
            disabled={busy}
            onClick={() => {
              const reason = prompt("Motivo del rechazo (opcional)") ?? "";
              act(actions.reject(c.id, reason));
            }}
          >
            Rechazar
          </button>
        </div>
      )}
      {err && <div className="error small">{err}</div>}
    </div>
  );
}

function describe(e: TimelineEvent): string {
  const d = e.data as Record<string, unknown>;
  switch (e.kind) {
    case "conversation.opened":
      return "Caso abierto";
    case "flow.category_selected":
      return `Eligió ${d.category}`;
    case "flow.topic_selected":
      return `Tema: ${d.topic}`;
    case "flow.not_solved":
      return `No se solucionó (intento ${d.attempt})`;
    case "flow.redirected":
      return `Redirigido a ${d.to}`;
    case "integration.step":
      return `API ${d.step} ${d.ok === false ? `✗ ${d.error}` : `✓${d.ms != null ? ` ${d.ms} ms` : ""}${d.found === false ? " (no encontrado)" : ""}`}`;
    case "rules.evaluated":
      return d.rule ? `Regla aplicada: ${d.rule}` : "Ninguna regla aplica";
    case "conversation.escalated":
      return `Escalado a nivel ${d.level}: ${d.reason}`;
    case "conversation.assigned":
      return `Asignado a ${d.agent}${d.auto ? " (automático)" : ""}`;
    case "conversation.resolved":
      return `Resuelto por ${d.by}`;
    case "conversation.csat":
      return `CSAT ${d.score}/5`;
    case "conversation.reopened":
      return "Caso reabierto";
    case "conversation.closed":
      return `Cerrado (${d.reason})`;
    default:
      return e.kind;
  }
}
