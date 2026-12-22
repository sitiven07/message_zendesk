"use client";

import { useEffect, useState } from "react";
import { DEMO_AGENTS } from "../../constants/demo-data";
import { useAgents, useAuthAgents, useMe, type AuthAgent } from "../../lib/hooks";
import { api } from "../../lib/api";
import { initials } from "../../lib/format";
import { Card } from "../ui/Card";
import { SH, PageTitle } from "../ui/Card";
import { Bar } from "../ui/Bar";
import { Spinner } from "../ui/Spinner";

const ROLE_COLOR: Record<string, string> = { admin: "#8B5CF6", operator: "#0E7490" };
const ROLE_LABEL: Record<string, string> = { admin: "Admin", operator: "Operador" };

function RoleBadge({ role }: { role: string }) {
  const c = ROLE_COLOR[role] ?? "#64748B";
  return (
    <span style={{ padding: "2px 8px", borderRadius: 12, fontSize: 9, fontWeight: 700, background: c + "18", color: c, border: `1px solid ${c}40`, letterSpacing: 0.4 }}>
      {ROLE_LABEL[role] ?? role}
    </span>
  );
}

function RoleModal({ agent, onClose, onSaved }: { agent: AuthAgent; onClose: () => void; onSaved: () => void }) {
  const [role, setRole] = useState(agent.role);
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState("");

  async function save() {
    setSaving(true);
    setErr("");
    try {
      await api(`/api/auth/agents/${agent.id}/role`, { method: "PATCH", body: JSON.stringify({ role }) });
      onSaved();
      onClose();
    } catch (e) { setErr(String(e)); }
    finally { setSaving(false); }
  }

  return (
    <div style={{ position: "fixed", inset: 0, zIndex: 60, display: "flex", alignItems: "center", justifyContent: "center" }}>
      <div onClick={onClose} style={{ position: "absolute", inset: 0, background: "rgba(0,0,0,0.4)" }} />
      <div style={{ position: "relative", background: "var(--surface)", border: "1px solid var(--border)", borderRadius: 14, padding: 28, width: 340, zIndex: 1 }}>
        <div style={{ fontSize: 15, fontWeight: 700, color: "var(--text-1)", marginBottom: 6 }}>Cambiar rol</div>
        <div style={{ fontSize: 12, color: "var(--text-3)", marginBottom: 20 }}>{agent.name}</div>
        <div style={{ display: "flex", gap: 10, marginBottom: 20 }}>
          {(["admin", "operator"] as const).map(r => (
            <button key={r} onClick={() => setRole(r)} style={{ flex: 1, padding: "11px 0", borderRadius: 9, border: `2px solid ${role === r ? ROLE_COLOR[r] : "var(--border)"}`, background: role === r ? ROLE_COLOR[r] + "15" : "transparent", color: role === r ? ROLE_COLOR[r] : "var(--text-3)", cursor: "pointer", fontSize: 13, fontWeight: 700, fontFamily: "inherit", transition: "all 0.15s" }}>
              {ROLE_LABEL[r]}
            </button>
          ))}
        </div>
        <div style={{ fontSize: 11, color: "var(--text-4)", marginBottom: 16, lineHeight: 1.5 }}>
          {role === "admin" ? "Acceso completo a todas las secciones y configuración." : "Solo accede a Conversaciones y Tickets asignados."}
        </div>
        {err && <div style={{ color: "#EF4444", fontSize: 11, marginBottom: 10 }}>{err}</div>}
        <div style={{ display: "flex", gap: 8 }}>
          <button onClick={save} disabled={saving} style={{ flex: 1, padding: "10px 0", borderRadius: 8, background: "var(--accent)", color: "#fff", border: "none", cursor: "pointer", fontSize: 13, fontWeight: 700, fontFamily: "inherit", opacity: saving ? 0.7 : 1 }}>{saving ? "Guardando..." : "Guardar"}</button>
          <button onClick={onClose} style={{ padding: "10px 18px", borderRadius: 8, background: "var(--surface-alt)", color: "var(--text-2)", border: "1px solid var(--border)", cursor: "pointer", fontSize: 13, fontFamily: "inherit" }}>Cancelar</button>
        </div>
      </div>
    </div>
  );
}

const SC: Record<string, string> = {
  online: "#10B981", busy: "#F59E0B", away: "#64748B", offline: "#334155",
};

export function AgentsView() {
  const [ready, setReady] = useState(false);
  const [roleTarget, setRoleTarget] = useState<AuthAgent | null>(null);
  const [tick, setTick] = useState(0);
  const { data: realAgents, loading } = useAgents();
  const { data: authAgents } = useAuthAgents();
  const { data: me } = useMe();
  const isSupervisor = !!(me?.agent?.is_supervisor || me?.agent?.role === "admin");

  useEffect(() => { setReady(false); const t = setTimeout(() => setReady(true), 200); return () => clearTimeout(t); }, [loading, tick]);
  const isReal = !!(realAgents && realAgents.length > 0);

  // Merge role info from authAgents into realAgents
  const agentRoles: Record<number, string> = {};
  (authAgents ?? []).forEach(a => { agentRoles[a.id] = a.role; });

  return (
    <div style={{ padding: "20px 24px 32px" }}>
      <PageTitle title="Agentes" sub={isReal ? "Datos reales del backend · disponibilidad actual" : "Rendimiento, disponibilidad y carga de trabajo"} />
      {loading && <Spinner />}

      {!loading && isReal && (
        <>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(5,1fr)", gap: 12, marginBottom: 20 }}>
            {realAgents!.map((a, i) => (
              <Card key={a.id} delay={i * 70} pad="18px 20px" style={{ textAlign: "center" }}>
                <div style={{ width: 48, height: 48, borderRadius: 14, background: "var(--accent-bg2)", border: "1px solid var(--border)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 16, fontWeight: 700, color: "var(--accent)", margin: "0 auto 12px" }}>{initials(a.name)}</div>
                <div style={{ fontSize: 12, fontWeight: 600, color: "var(--text-1)", marginBottom: 4 }}>{a.name}</div>
                <div style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: 5, marginBottom: 8 }}>
                  <div style={{ width: 7, height: 7, borderRadius: "50%", background: SC[a.status] ?? "#64748B", boxShadow: `0 0 6px ${SC[a.status] ?? "#64748B"}` }} />
                  <span style={{ fontSize: 9, color: SC[a.status] ?? "#64748B" }}>{a.status}</span>
                </div>
                <div style={{ marginBottom: 8 }}><RoleBadge role={agentRoles[a.id] ?? "operator"} /></div>
                <div style={{ padding: "6px 4px", background: "var(--surface-alt)", borderRadius: 7, fontSize: 10, color: "var(--text-3)" }}>{a.level}</div>
              </Card>
            ))}
          </div>
          <Card delay={400} pad="18px 0">
            <div style={{ padding: "0 22px 14px" }}><SH title="Agentes del sistema" sub="Lista actual · disponibilidad en tiempo real" /></div>
            <table style={{ width: "100%", borderCollapse: "collapse" }}>
              <thead><tr style={{ borderBottom: "1px solid var(--border-subtle)" }}>
                {["Agente", "Rol", "Nivel", "Estado", ...(isSupervisor ? [""] : [])].map(h => <th key={h} style={{ padding: "7px 14px", textAlign: "left", fontSize: 9, color: "var(--text-4)", fontWeight: 500, letterSpacing: 0.8, textTransform: "uppercase" }}>{h}</th>)}
              </tr></thead>
              <tbody>
                {realAgents!.map((a, i) => {
                  const authA = (authAgents ?? []).find(x => x.id === a.id);
                  return (
                    <tr key={a.id} style={{ borderBottom: "1px solid var(--surface-row)", opacity: ready ? 1 : 0, transition: `opacity 0.4s ease ${i * 60}ms` }}>
                      <td style={{ padding: "12px 14px" }}>
                        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                          <div style={{ width: 28, height: 28, borderRadius: 7, background: "var(--accent-bg)", border: "1px solid var(--border)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 10, fontWeight: 700, color: "var(--accent)" }}>{initials(a.name)}</div>
                          <span style={{ fontSize: 12, color: "var(--text-1)", fontWeight: 500 }}>{a.name}</span>
                        </div>
                      </td>
                      <td style={{ padding: "12px 14px" }}><RoleBadge role={agentRoles[a.id] ?? "operator"} /></td>
                      <td style={{ padding: "12px 14px", fontSize: 12, color: "var(--text-2)" }}>{a.level}</td>
                      <td style={{ padding: "12px 14px" }}>
                        <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                          <div style={{ width: 7, height: 7, borderRadius: "50%", background: SC[a.status] ?? "#64748B", boxShadow: `0 0 5px ${SC[a.status] ?? "#64748B"}` }} />
                          <span style={{ fontSize: 11, color: SC[a.status] ?? "#64748B" }}>{a.status}</span>
                        </div>
                      </td>
                      {isSupervisor && (
                        <td style={{ padding: "12px 14px" }}>
                          <button onClick={() => authA && setRoleTarget(authA)} style={{ padding: "4px 11px", borderRadius: 7, background: "var(--surface-alt2)", color: "var(--accent)", border: "1px solid var(--border)", cursor: "pointer", fontSize: 11, fontWeight: 600, fontFamily: "inherit" }}>
                            Rol
                          </button>
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </Card>
        </>
      )}

      {!loading && !isReal && (
        <>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(5,1fr)", gap: 12, marginBottom: 20 }}>
            {DEMO_AGENTS.map((a, i) => (
              <Card key={i} delay={i * 70} pad="18px 20px" style={{ textAlign: "center" }}>
                <div style={{ width: 48, height: 48, borderRadius: 14, background: "var(--accent-bg2)", border: "1px solid var(--border)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 16, fontWeight: 700, color: "var(--accent)", margin: "0 auto 12px" }}>{a.av}</div>
                <div style={{ fontSize: 12, fontWeight: 600, color: "var(--text-1)", marginBottom: 4 }}>{a.name}</div>
                <div style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: 5, marginBottom: 12 }}>
                  <div style={{ width: 7, height: 7, borderRadius: "50%", background: SC[a.st], boxShadow: `0 0 6px ${SC[a.st]}` }} />
                  <span style={{ fontSize: 9, color: SC[a.st] }}>{a.st}</span>
                </div>
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}>
                  {[{ l: "Casos", v: a.cases }, { l: "CSAT", v: `★${a.csat}` }].map(m => (
                    <div key={m.l} style={{ padding: "6px 4px", background: "var(--surface-alt)", borderRadius: 7 }}>
                      <div style={{ fontSize: 13, fontWeight: 700, color: "var(--text-1)" }}>{m.v}</div>
                      <div style={{ fontSize: 8, color: "var(--text-4)" }}>{m.l}</div>
                    </div>
                  ))}
                </div>
                <div style={{ marginTop: 12 }}><Bar value={a.score} color={a.score > 90 ? "#10B981" : a.score > 75 ? "var(--accent)" : "#F59E0B"} delay={i * 70 + 200} /></div>
              </Card>
            ))}
          </div>
          <Card delay={400} pad="18px 0">
            <div style={{ padding: "0 22px 14px" }}><SH title="Tabla de rendimiento" sub="Demo · inicia backend para datos reales" /></div>
            <table style={{ width: "100%", borderCollapse: "collapse" }}>
              <thead><tr style={{ borderBottom: "1px solid var(--border-subtle)" }}>
                {["Agente", "Casos", "Resueltos", "Bot %", "CSAT", "T. prom.", "Cola", "Score"].map(h => <th key={h} style={{ padding: "7px 14px", textAlign: "left", fontSize: 9, color: "var(--text-4)", fontWeight: 500, letterSpacing: 0.8, textTransform: "uppercase" }}>{h}</th>)}
              </tr></thead>
              <tbody>
                {DEMO_AGENTS.map((a, i) => (
                  <tr key={i} style={{ borderBottom: "1px solid var(--surface-row)", opacity: ready ? 1 : 0, transition: `opacity 0.4s ease ${i * 60}ms` }}>
                    <td style={{ padding: "12px 14px" }}>
                      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                        <div style={{ width: 28, height: 28, borderRadius: 7, background: "var(--accent-bg)", border: "1px solid var(--border)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 10, fontWeight: 700, color: "var(--accent)" }}>{a.av}</div>
                        <span style={{ fontSize: 12, color: "var(--text-1)", fontWeight: 500 }}>{a.name}</span>
                      </div>
                    </td>
                    <td style={{ padding: "12px 14px", fontSize: 13, fontWeight: 600, color: "var(--text-1)" }}>{a.cases}</td>
                    <td style={{ padding: "12px 14px", fontSize: 12, color: "#10B981" }}>{a.resolved}</td>
                    <td style={{ padding: "12px 14px", fontSize: 12, color: "#8B5CF6" }}>{a.bot_rate}%</td>
                    <td style={{ padding: "12px 14px", fontSize: 12, color: "#F59E0B", fontWeight: 600 }}>★ {a.csat}</td>
                    <td style={{ padding: "12px 14px", fontSize: 11, color: "var(--text-2)" }}>{a.avg}</td>
                    <td style={{ padding: "12px 14px", fontSize: 12, color: a.q > 5 ? "#EF4444" : a.q > 2 ? "#F59E0B" : "#10B981", fontWeight: 600 }}>{a.q}</td>
                    <td style={{ padding: "12px 14px", width: 120 }}>
                      <div style={{ display: "flex", alignItems: "center", gap: 7 }}>
                        <div style={{ flex: 1, height: 4, background: "var(--surface-alt2)", borderRadius: 2, overflow: "hidden" }}>
                          <div style={{ height: "100%", width: `${a.score}%`, borderRadius: 2, background: a.score > 90 ? "#10B981" : a.score > 75 ? "var(--accent)" : "#F59E0B" }} />
                        </div>
                        <span style={{ fontSize: 10, color: "var(--text-3)", width: 24 }}>{a.score}</span>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        </>
      )}

      {roleTarget && (
        <RoleModal
          agent={roleTarget}
          onClose={() => setRoleTarget(null)}
          onSaved={() => setTick(t => t + 1)}
        />
      )}
    </div>
  );
}
