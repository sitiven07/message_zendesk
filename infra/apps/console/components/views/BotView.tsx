"use client";

import { useEffect, useState } from "react";
import { DEMO_INTENTS } from "../../constants/demo-data";
import { useCounter } from "../../lib/ui-hooks";
import { Card } from "../ui/Card";
import { SH, PageTitle } from "../ui/Card";
import { Gauge } from "../ui/Gauge";
import { Bar } from "../ui/Bar";

export function BotView() {
  const cont = useCounter(68, 1100, 100);
  const [ready, setReady] = useState(false);
  useEffect(() => { const t = setTimeout(() => setReady(true), 300); return () => clearTimeout(t); }, []);

  return (
    <div style={{ padding: "20px 24px 32px" }}>
      <PageTitle title="Bot & IA" sub="Orquestación predictiva · rendimiento del motor de IA" />
      <div style={{ display: "grid", gridTemplateColumns: "repeat(3,1fr)", gap: 14, marginBottom: 20 }}>
        {[
          { label: "Resolución autónoma IA", value: `${cont}%`, color: "#10B981", gauge: cont },
          { label: "Siguiente Mejor Acción",  value: "Activa",    color: "var(--accent)", sub: "NBA en tiempo real" },
          { label: "Alertas cuello botella",  value: "2",         color: "#F59E0B", sub: "Messenger · alta latencia" },
        ].map((m, i) => (
          <Card key={i} delay={i * 80} pad="20px 22px">
            <div style={{ fontSize: 9, color: "var(--text-3)", letterSpacing: 1, textTransform: "uppercase", marginBottom: 10 }}>{m.label}</div>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
              <div>
                <div style={{ fontSize: 28, fontWeight: 700, color: m.color, letterSpacing: -0.8 }}>{m.value}</div>
                {"sub" in m && m.sub && <div style={{ fontSize: 10, color: "var(--text-4)", marginTop: 4 }}>{m.sub}</div>}
              </div>
              {"gauge" in m && m.gauge != null && <Gauge value={m.gauge} color={m.color} />}
            </div>
          </Card>
        ))}
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 340px", gap: 16 }}>
        <Card delay={300} pad="18px 0">
          <div style={{ padding: "0 22px 14px" }}><SH title="Top intenciones manejadas" sub="Volumen hoy · tasa de resolución bot" /></div>
          <table style={{ width: "100%", borderCollapse: "collapse" }}>
            <thead><tr style={{ borderBottom: "1px solid var(--border-subtle)" }}>
              {["Intención", "Conversaciones", "Resueltas por bot", "Efectividad"].map(h => <th key={h} style={{ padding: "7px 14px", textAlign: "left", fontSize: 9, color: "var(--text-4)", fontWeight: 500, letterSpacing: 0.8, textTransform: "uppercase" }}>{h}</th>)}
            </tr></thead>
            <tbody>
              {DEMO_INTENTS.map((it, i) => (
                <tr key={i} style={{ borderBottom: "1px solid var(--surface-row)", opacity: ready ? 1 : 0, transition: `opacity 0.4s ease ${i * 60}ms` }}>
                  <td style={{ padding: "12px 14px" }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <div style={{ width: 8, height: 8, borderRadius: 2, background: it.color, boxShadow: `0 0 5px ${it.color}` }} />
                      <span style={{ fontSize: 11, color: "var(--text-1)" }}>{it.intent}</span>
                    </div>
                  </td>
                  <td style={{ padding: "12px 14px", fontSize: 12, fontWeight: 600, color: "var(--text-1)" }}>{it.count}</td>
                  <td style={{ padding: "12px 14px", fontSize: 12, color: "var(--text-2)" }}>{Math.round(it.count * it.resolved / 100)}</td>
                  <td style={{ padding: "12px 14px", width: 140 }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <div style={{ flex: 1, height: 5, background: "var(--surface-alt2)", borderRadius: 3, overflow: "hidden" }}>
                        <div style={{ height: "100%", borderRadius: 3, background: it.color, width: ready ? `${it.resolved}%` : "0%", transition: `width 1s ease ${i * 60 + 300}ms` }} />
                      </div>
                      <span style={{ fontSize: 10, color: "var(--text-2)", width: 28 }}>{it.resolved}%</span>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
        <Card delay={380} pad="20px 22px">
          <SH title="Configuración bot" sub="Estado del motor IA" />
          {[
            { label: "Contención",        value: cont, color: "#10B981" },
            { label: "Éxito resolución",  value: 78,   color: "var(--accent)" },
            { label: "Satisfacción",      value: 82,   color: "#8B5CF6" },
            { label: "Turnos promedio",   value: 42,   color: "#F59E0B" },
          ].map((m, i) => (
            <div key={i} style={{ marginBottom: 16 }}>
              <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 5 }}>
                <span style={{ fontSize: 11, color: "var(--text-2)" }}>{m.label}</span>
                <span style={{ fontSize: 12, fontWeight: 600, color: "var(--text-1)" }}>{m.value}{m.label === "Turnos promedio" ? " turn" : "%"}</span>
              </div>
              <Bar value={m.value} color={m.color} delay={i * 80 + 300} />
            </div>
          ))}
        </Card>
      </div>
    </div>
  );
}
