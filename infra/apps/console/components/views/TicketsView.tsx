"use client";

import { useState } from "react";
import { useTickets, useTicketNotes, useAuthAgents, type TicketItem } from "../../lib/hooks";
import { api } from "../../lib/api";
import { Card, PageTitle, SH } from "../ui/Card";
import { Spinner } from "../ui/Spinner";
import { extractList } from "../../lib/hooks";

const STATUS_COLOR: Record<string, string> = {
  open: "#3B82F6",
  in_progress: "#F59E0B",
  pending: "#8B5CF6",
  resolved: "#10B981",
  closed: "#64748B",
};

const PRIORITY_COLOR: Record<number, string> = {
  1: "#10B981",
  2: "#3B82F6",
  3: "#F59E0B",
  4: "#EF4444",
};

const STATUS_OPTIONS = [
  { value: "", label: "Todos" },
  { value: "open", label: "Abierto" },
  { value: "in_progress", label: "En progreso" },
  { value: "pending", label: "Pendiente" },
  { value: "resolved", label: "Resuelto" },
  { value: "closed", label: "Cerrado" },
];

function Badge({ label, color }: { label: string; color: string }) {
  return (
    <span style={{
      display: "inline-flex", alignItems: "center", gap: 4,
      padding: "2px 9px", borderRadius: 20, fontSize: 10, fontWeight: 600,
      background: color + "18", color, border: `1px solid ${color}40`,
    }}>
      <span style={{ width: 5, height: 5, borderRadius: "50%", background: color, flexShrink: 0 }} />
      {label}
    </span>
  );
}

function TicketSlideOver({
  ticket,
  agents,
  onClose,
  onSaved,
}: {
  ticket: TicketItem | null;
  agents: { id: number; name: string }[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const isNew = !ticket;
  const [title, setTitle] = useState(ticket?.title ?? "");
  const [desc, setDesc] = useState(ticket?.description ?? "");
  const [status, setStatus] = useState(ticket?.status ?? "open");
  const [priority, setPriority] = useState(String(ticket?.priority ?? 2));
  const [assignedTo, setAssignedTo] = useState(String(ticket?.assigned_to ?? ""));
  const [noteBody, setNoteBody] = useState("");
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState("");
  const { notes } = useTicketNotes(ticket?.id ?? null);

  async function save() {
    if (!title.trim()) { setErr("El título es obligatorio"); return; }
    setSaving(true);
    setErr("");
    try {
      const payload: Record<string, unknown> = {
        title: title.trim(),
        description: desc.trim(),
        status,
        priority: Number(priority),
        assigned_to: assignedTo ? Number(assignedTo) : null,
      };
      if (isNew) {
        await api("/api/v1/tickets/", { method: "POST", body: JSON.stringify(payload) });
      } else {
        await api(`/api/v1/tickets/${ticket!.id}/`, { method: "PATCH", body: JSON.stringify(payload) });
      }
      onSaved();
      onClose();
    } catch (e) {
      setErr(String(e));
    } finally {
      setSaving(false);
    }
  }

  async function addNote() {
    if (!noteBody.trim() || !ticket) return;
    await api(`/api/v1/tickets/${ticket.id}/notes/`, {
      method: "POST",
      body: JSON.stringify({ body: noteBody.trim(), is_internal: true }),
    });
    setNoteBody("");
    onSaved();
  }

  const inp = (value: string, onChange: (v: string) => void, placeholder: string, multiline?: boolean) =>
    multiline ? (
      <textarea value={value} onChange={e => onChange(e.target.value)} placeholder={placeholder}
        rows={3} style={{ width: "100%", padding: "8px 10px", borderRadius: 7, border: "1px solid var(--border)", background: "var(--surface-alt)", color: "var(--text-1)", fontSize: 13, resize: "vertical", fontFamily: "inherit" }} />
    ) : (
      <input value={value} onChange={e => onChange(e.target.value)} placeholder={placeholder}
        style={{ width: "100%", padding: "8px 10px", borderRadius: 7, border: "1px solid var(--border)", background: "var(--surface-alt)", color: "var(--text-1)", fontSize: 13, fontFamily: "inherit" }} />
    );

  const sel = (value: string, onChange: (v: string) => void, options: { value: string; label: string }[]) => (
    <select value={value} onChange={e => onChange(e.target.value)}
      style={{ width: "100%", padding: "8px 10px", borderRadius: 7, border: "1px solid var(--border)", background: "var(--surface-alt)", color: "var(--text-1)", fontSize: 13, fontFamily: "inherit" }}>
      {options.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
    </select>
  );

  return (
    <div style={{ position: "fixed", inset: 0, zIndex: 50 }}>
      <div onClick={onClose} style={{ position: "absolute", inset: 0, background: "rgba(0,0,0,0.35)" }} />
      <div style={{ position: "absolute", right: 0, top: 0, bottom: 0, width: 480, background: "var(--surface)", borderLeft: "1px solid var(--border)", display: "flex", flexDirection: "column", animation: "slideInRight 0.22s ease" }}>
        <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", padding: "20px 24px", borderBottom: "1px solid var(--border-subtle)" }}>
          <div style={{ fontSize: 15, fontWeight: 700, color: "var(--text-1)" }}>{isNew ? "Nuevo ticket" : `Ticket #${ticket!.id}`}</div>
          <button onClick={onClose} style={{ background: "none", border: "none", cursor: "pointer", color: "var(--text-3)", fontSize: 20 }}>✕</button>
        </div>

        <div style={{ flex: 1, overflowY: "auto", padding: "20px 24px", display: "flex", flexDirection: "column", gap: 14 }}>
          <div>
            <div style={{ fontSize: 11, color: "var(--text-4)", marginBottom: 5, fontWeight: 600, letterSpacing: 0.5, textTransform: "uppercase" }}>Título *</div>
            {inp(title, setTitle, "Describe el problema brevemente")}
          </div>
          <div>
            <div style={{ fontSize: 11, color: "var(--text-4)", marginBottom: 5, fontWeight: 600, letterSpacing: 0.5, textTransform: "uppercase" }}>Descripción</div>
            {inp(desc, setDesc, "Detalla el problema...", true)}
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 }}>
            <div>
              <div style={{ fontSize: 11, color: "var(--text-4)", marginBottom: 5, fontWeight: 600, letterSpacing: 0.5, textTransform: "uppercase" }}>Estado</div>
              {sel(status, setStatus, STATUS_OPTIONS.slice(1))}
            </div>
            <div>
              <div style={{ fontSize: 11, color: "var(--text-4)", marginBottom: 5, fontWeight: 600, letterSpacing: 0.5, textTransform: "uppercase" }}>Prioridad</div>
              {sel(priority, setPriority, [
                { value: "1", label: "Baja" }, { value: "2", label: "Media" },
                { value: "3", label: "Alta" }, { value: "4", label: "Urgente" },
              ])}
            </div>
          </div>
          <div>
            <div style={{ fontSize: 11, color: "var(--text-4)", marginBottom: 5, fontWeight: 600, letterSpacing: 0.5, textTransform: "uppercase" }}>Asignado a</div>
            {sel(assignedTo, setAssignedTo, [
              { value: "", label: "Sin asignar" },
              ...agents.map(a => ({ value: String(a.id), label: a.name })),
            ])}
          </div>

          {!isNew && (
            <div>
              <div style={{ fontSize: 11, color: "var(--text-4)", marginBottom: 8, fontWeight: 600, letterSpacing: 0.5, textTransform: "uppercase" }}>Notas internas ({notes.length})</div>
              {notes.map(n => (
                <div key={n.id} style={{ padding: "10px 12px", background: "var(--surface-alt)", borderRadius: 8, marginBottom: 7, fontSize: 12, color: "var(--text-2)" }}>
                  <div style={{ fontSize: 10, color: "var(--text-4)", marginBottom: 4 }}>{n.author_name ?? "Sistema"} · {new Date(n.created_at).toLocaleString("es")}</div>
                  {n.body}
                </div>
              ))}
              <div style={{ display: "flex", gap: 8, marginTop: 6 }}>
                <input value={noteBody} onChange={e => setNoteBody(e.target.value)} placeholder="Agregar nota interna..."
                  style={{ flex: 1, padding: "7px 10px", borderRadius: 7, border: "1px solid var(--border)", background: "var(--surface-alt)", color: "var(--text-1)", fontSize: 12, fontFamily: "inherit" }} />
                <button onClick={addNote} style={{ padding: "7px 14px", borderRadius: 7, background: "var(--accent)", color: "#fff", border: "none", cursor: "pointer", fontSize: 12, fontWeight: 600, fontFamily: "inherit" }}>+</button>
              </div>
            </div>
          )}

          {err && <div style={{ color: "#EF4444", fontSize: 12 }}>{err}</div>}
        </div>

        <div style={{ padding: "16px 24px", borderTop: "1px solid var(--border-subtle)", display: "flex", gap: 10 }}>
          <button onClick={save} disabled={saving} style={{ flex: 1, padding: "11px 0", borderRadius: 9, background: "var(--accent)", color: "#fff", border: "none", cursor: "pointer", fontSize: 14, fontWeight: 700, fontFamily: "inherit", opacity: saving ? 0.7 : 1 }}>
            {saving ? "Guardando..." : isNew ? "Crear ticket" : "Guardar cambios"}
          </button>
          <button onClick={onClose} style={{ padding: "11px 20px", borderRadius: 9, background: "var(--surface-alt)", color: "var(--text-2)", border: "1px solid var(--border)", cursor: "pointer", fontSize: 14, fontFamily: "inherit" }}>Cancelar</button>
        </div>
      </div>
    </div>
  );
}

export function TicketsView() {
  const [statusFilter, setStatusFilter] = useState("");
  const [selected, setSelected] = useState<TicketItem | null | "new">(null);
  const [tick, setTick] = useState(0);
  const { data: rawTickets, loading } = useTickets(statusFilter || undefined);
  const { data: rawAgents } = useAuthAgents();
  const tickets = rawTickets ?? [];
  const agents = extractList(rawAgents).map(a => ({ id: a.id, name: a.name }));

  const stats = {
    open: tickets.filter(t => t.status === "open").length,
    in_progress: tickets.filter(t => t.status === "in_progress").length,
    resolved: tickets.filter(t => t.status === "resolved").length,
    urgent: tickets.filter(t => t.priority === 4).length,
  };

  return (
    <div style={{ padding: "20px 24px 32px" }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 20 }}>
        <PageTitle title="Tickets" sub="Gestión de casos con trazabilidad completa" />
        <button onClick={() => setSelected("new")} style={{ display: "flex", alignItems: "center", gap: 7, padding: "9px 18px", borderRadius: 9, background: "var(--accent)", color: "#fff", border: "none", cursor: "pointer", fontSize: 13, fontWeight: 700, fontFamily: "inherit" }}>
          + Nuevo ticket
        </button>
      </div>

      {/* KPIs */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(4,1fr)", gap: 12, marginBottom: 20 }}>
        {[
          { label: "Abiertos", value: stats.open, color: STATUS_COLOR.open },
          { label: "En progreso", value: stats.in_progress, color: STATUS_COLOR.in_progress },
          { label: "Resueltos", value: stats.resolved, color: STATUS_COLOR.resolved },
          { label: "Urgentes", value: stats.urgent, color: PRIORITY_COLOR[4] },
        ].map(({ label, value, color }, i) => (
          <Card key={i} delay={i * 60} pad="16px 20px">
            <div style={{ fontSize: 24, fontWeight: 800, color }}>{value}</div>
            <div style={{ fontSize: 11, color: "var(--text-4)", marginTop: 2 }}>{label}</div>
          </Card>
        ))}
      </div>

      {/* Filtros */}
      <Card delay={200} pad="14px 20px" style={{ marginBottom: 16 }}>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          {STATUS_OPTIONS.map(o => (
            <button key={o.value} onClick={() => setStatusFilter(o.value)}
              style={{ padding: "5px 14px", borderRadius: 20, fontSize: 12, fontWeight: 500, border: `1px solid ${statusFilter === o.value ? "var(--accent)" : "var(--border)"}`, background: statusFilter === o.value ? "var(--accent)" : "transparent", color: statusFilter === o.value ? "#fff" : "var(--text-3)", cursor: "pointer", fontFamily: "inherit", transition: "all 0.15s" }}>
              {o.label}
            </button>
          ))}
        </div>
      </Card>

      {/* Tabla */}
      <Card delay={300} pad="0">
        <div style={{ padding: "14px 22px 10px" }}>
          <SH title="Lista de tickets" sub={`${tickets.length} ticket${tickets.length !== 1 ? "s" : ""}`} />
        </div>
        {loading && <div style={{ padding: 24 }}><Spinner /></div>}
        {!loading && tickets.length === 0 && (
          <div style={{ padding: 32, textAlign: "center", color: "var(--text-4)", fontSize: 13 }}>
            No hay tickets {statusFilter ? `con estado "${STATUS_OPTIONS.find(o => o.value === statusFilter)?.label}"` : "aún"}.
          </div>
        )}
        {!loading && tickets.length > 0 && (
          <table style={{ width: "100%", borderCollapse: "collapse" }}>
            <thead>
              <tr style={{ borderBottom: "1px solid var(--border-subtle)" }}>
                {["#", "Título", "Estado", "Prioridad", "Asignado a", "Creado", ""].map(h => (
                  <th key={h} style={{ padding: "7px 14px", textAlign: "left", fontSize: 9, color: "var(--text-4)", fontWeight: 500, letterSpacing: 0.8, textTransform: "uppercase" }}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {tickets.map((t, i) => (
                <tr key={t.id} style={{ borderBottom: "1px solid var(--surface-row)", opacity: 1, transition: `opacity 0.3s ease ${i * 40}ms` }}>
                  <td style={{ padding: "11px 14px", fontSize: 11, color: "var(--text-4)", fontWeight: 600 }}>#{t.id}</td>
                  <td style={{ padding: "11px 14px" }}>
                    <div style={{ fontSize: 13, color: "var(--text-1)", fontWeight: 500, maxWidth: 220, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{t.title}</div>
                    {t.description && <div style={{ fontSize: 10, color: "var(--text-4)", marginTop: 2, maxWidth: 220, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{t.description}</div>}
                  </td>
                  <td style={{ padding: "11px 14px" }}>
                    <Badge label={t.status_label} color={STATUS_COLOR[t.status] ?? "#64748B"} />
                  </td>
                  <td style={{ padding: "11px 14px" }}>
                    <span style={{ fontSize: 11, color: PRIORITY_COLOR[t.priority] ?? "#64748B", fontWeight: 700 }}>
                      {"▲".repeat(Math.min(t.priority, 4))} {t.priority_label}
                    </span>
                  </td>
                  <td style={{ padding: "11px 14px", fontSize: 12, color: "var(--text-2)" }}>
                    {t.assigned_to_name ?? <span style={{ color: "var(--text-4)" }}>Sin asignar</span>}
                  </td>
                  <td style={{ padding: "11px 14px", fontSize: 11, color: "var(--text-4)" }}>
                    {new Date(t.created_at).toLocaleDateString("es")}
                  </td>
                  <td style={{ padding: "11px 14px" }}>
                    <button onClick={() => setSelected(t)}
                      style={{ padding: "4px 12px", borderRadius: 7, background: "var(--surface-alt2)", color: "var(--accent)", border: "1px solid var(--border)", cursor: "pointer", fontSize: 11, fontWeight: 600, fontFamily: "inherit" }}>
                      Ver
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>

      {selected !== null && (
        <TicketSlideOver
          ticket={selected === "new" ? null : selected}
          agents={agents}
          onClose={() => setSelected(null)}
          onSaved={() => setTick(t => t + 1)}
          key={tick}
        />
      )}
    </div>
  );
}
