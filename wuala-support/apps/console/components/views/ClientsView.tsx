"use client";

import { useEffect, useState } from "react";
import { DEMO_CLIENTES, DEMO_CHANNELS } from "../../constants/demo-data";
import { useCounter } from "../../lib/ui-hooks";
import { Card } from "../ui/Card";
import { SH, PageTitle } from "../ui/Card";
import { Bar } from "../ui/Bar";
import { ChannelChip } from "../ui/ChannelChip";

const SEGMENTS = [
  { label: "VIP",        value: 12, color: "#F59E0B", count: 1778 },
  { label: "Recurrentes",value: 45, color: "#22D3EE", count: 6669 },
  { label: "Nuevos",     value: 30, color: "#10B981", count: 4446 },
  { label: "En riesgo",  value: 13, color: "#EF4444", count: 1927 },
];
const SEG_COLORS: Record<string, string> = {
  VIP: "#F59E0B", Recurrente: "#22D3EE", Nuevo: "#10B981", "En riesgo": "#EF4444",
};

export function ClientsView() {
  const total   = useCounter(14820, 1100, 100);
  const activos = useCounter(1247, 1100, 180);
  const nuevos  = useCounter(83, 1100, 250);
  const [ready, setReady] = useState(false);
  useEffect(() => { const t = setTimeout(() => setReady(true), 300); return () => clearTimeout(t); }, []);

  return (
    <div style={{ padding: "20px 24px 32px" }}>
      <PageTitle title="Clientes · CDP 360°" sub="Perfil unificado de clientes y segmentación" />
      <div style={{ display: "grid", gridTemplateColumns: "repeat(4,1fr)", gap: 12, marginBottom: 20 }}>
        {[
          { label: "Total clientes", value: total.toLocaleString(), color: "var(--accent)" },
          { label: "Activos hoy",    value: activos.toLocaleString(), color: "#10B981" },
          { label: "Nuevos hoy",     value: nuevos,                   color: "#F59E0B" },
          { label: "Recurrentes",    value: "68%",                    color: "#8B5CF6" },
        ].map((k, i) => (
          <Card key={i} delay={i * 70} pad="18px 20px">
            <div style={{ fontSize: 11, color: "var(--text-3)", letterSpacing: 1, textTransform: "uppercase", marginBottom: 8 }}>{k.label}</div>
            <div style={{ fontSize: 28, fontWeight: 700, color: k.color, letterSpacing: -0.8 }}>{k.value}</div>
          </Card>
        ))}
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "300px 1fr", gap: 16 }}>
        <Card delay={300} pad="20px 22px">
          <SH title="Segmentos de clientes" />
          {SEGMENTS.map((s, i) => (
            <div key={i} style={{ marginBottom: 16 }}>
              <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 5 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 7 }}>
                  <div style={{ width: 8, height: 8, borderRadius: 2, background: s.color }} />
                  <span style={{ fontSize: 11, color: "var(--text-2)" }}>{s.label}</span>
                </div>
                <div style={{ textAlign: "right" }}>
                  <span style={{ fontSize: 12, fontWeight: 700, color: "var(--text-1)" }}>{s.value}%</span>
                  <span style={{ fontSize: 9, color: "var(--text-4)", marginLeft: 6 }}>{s.count.toLocaleString()}</span>
                </div>
              </div>
              <Bar value={s.value} color={s.color} delay={i * 80 + 300} />
            </div>
          ))}
        </Card>
        <Card delay={360} pad="18px 0">
          <div style={{ padding: "0 22px 14px" }}><SH title="Clientes recientes" sub="Últimas interacciones registradas" /></div>
          <table style={{ width: "100%", borderCollapse: "collapse" }}>
            <thead><tr style={{ borderBottom: "1px solid var(--border-subtle)" }}>
              {["Cliente", "Segmento", "Conversaciones", "Canal", "Último contacto"].map(h => (
                <th key={h} style={{ padding: "7px 14px", textAlign: "left", fontSize: 9, color: "var(--text-4)", fontWeight: 500, letterSpacing: 0.8, textTransform: "uppercase" }}>{h}</th>
              ))}
            </tr></thead>
            <tbody>
              {DEMO_CLIENTES.map((c, i) => (
                <tr key={i} style={{ borderBottom: "1px solid var(--surface-row)", opacity: ready ? 1 : 0, transform: ready ? "none" : "translateX(-12px)", transition: `opacity 0.4s ease ${i * 60}ms,transform 0.4s ease ${i * 60}ms` }}>
                  <td style={{ padding: "12px 14px" }}><div style={{ fontSize: 12, fontWeight: 500, color: "var(--text-1)" }}>{c.name}</div></td>
                  <td style={{ padding: "12px 14px" }}><span style={{ fontSize: 10, fontWeight: 600, padding: "2px 8px", borderRadius: 20, background: `${SEG_COLORS[c.segment] ?? "#64748B"}18`, color: SEG_COLORS[c.segment] ?? "#64748B" }}>{c.segment}</span></td>
                  <td style={{ padding: "12px 14px", fontSize: 12, fontWeight: 600, color: "var(--text-1)" }}>{c.convs}</td>
                  <td style={{ padding: "12px 14px" }}><ChannelChip name={c.canal} color={DEMO_CHANNELS.find(ch => ch.name === c.canal)?.color ?? "#64748B"} /></td>
                  <td style={{ padding: "12px 14px", fontSize: 11, color: "var(--text-3)" }}>{c.ultimo}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      </div>
    </div>
  );
}
