"use client";

import { useEffect, useState } from "react";
import { DEMO_AGENTS } from "../../constants/demo-data";
import { useAgents } from "../../lib/hooks";
import { initials } from "../../lib/format";
import { Card } from "../ui/Card";
import { SH, PageTitle } from "../ui/Card";
import { Bar } from "../ui/Bar";
import { Spinner } from "../ui/Spinner";

const SC: Record<string, string> = {
  online: "#10B981", busy: "#F59E0B", away: "#64748B", offline: "#334155",
};

export function AgentsView() {
  const [ready, setReady] = useState(false);
  const { data: realAgents, loading } = useAgents();
  useEffect(() => { setReady(false); const t = setTimeout(() => setReady(true), 200); return () => clearTimeout(t); }, [loading]);
  const isReal = !!(realAgents && realAgents.length > 0);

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
                <div style={{ display: "flex", alignItems: "center", justifyContent: "center", gap: 5, marginBottom: 12 }}>
                  <div style={{ width: 7, height: 7, borderRadius: "50%", background: SC[a.status] ?? "#64748B", boxShadow: `0 0 6px ${SC[a.status] ?? "#64748B"}` }} />
                  <span style={{ fontSize: 9, color: SC[a.status] ?? "#64748B" }}>{a.status}</span>
                </div>
                <div style={{ padding: "6px 4px", background: "var(--surface-alt)", borderRadius: 7, fontSize: 10, color: "var(--text-3)" }}>{a.level}</div>
              </Card>
            ))}
          </div>
          <Card delay={400} pad="18px 0">
            <div style={{ padding: "0 22px 14px" }}><SH title="Agentes del sistema" sub="Lista actual · disponibilidad en tiempo real" /></div>
            <table style={{ width: "100%", borderCollapse: "collapse" }}>
              <thead><tr style={{ borderBottom: "1px solid var(--border-subtle)" }}>
                {["Agente", "Nivel", "Estado"].map(h => <th key={h} style={{ padding: "7px 14px", textAlign: "left", fontSize: 9, color: "var(--text-4)", fontWeight: 500, letterSpacing: 0.8, textTransform: "uppercase" }}>{h}</th>)}
              </tr></thead>
              <tbody>
                {realAgents!.map((a, i) => (
                  <tr key={a.id} style={{ borderBottom: "1px solid var(--surface-row)", opacity: ready ? 1 : 0, transition: `opacity 0.4s ease ${i * 60}ms` }}>
                    <td style={{ padding: "12px 14px" }}>
                      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                        <div style={{ width: 28, height: 28, borderRadius: 7, background: "var(--accent-bg)", border: "1px solid var(--border)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 10, fontWeight: 700, color: "var(--accent)" }}>{initials(a.name)}</div>
                        <span style={{ fontSize: 12, color: "var(--text-1)", fontWeight: 500 }}>{a.name}</span>
                      </div>
                    </td>
                    <td style={{ padding: "12px 14px", fontSize: 12, color: "var(--text-2)" }}>{a.level}</td>
                    <td style={{ padding: "12px 14px" }}>
                      <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                        <div style={{ width: 7, height: 7, borderRadius: "50%", background: SC[a.status] ?? "#64748B", boxShadow: `0 0 5px ${SC[a.status] ?? "#64748B"}` }} />
                        <span style={{ fontSize: 11, color: SC[a.status] ?? "#64748B" }}>{a.status}</span>
                      </div>
                    </td>
                  </tr>
                ))}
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
    </div>
  );
}
