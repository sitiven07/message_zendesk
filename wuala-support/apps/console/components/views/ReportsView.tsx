"use client";

import { useState } from "react";
import { DEMO_AGENTS, DEMO_CHANNELS } from "../../constants/demo-data";
import { useStats, fmtSeconds } from "../../lib/hooks";
import { downloadCSV } from "../../lib/utils";
import { IC } from "../../constants/icons";
import { Card } from "../ui/Card";
import { SH, PageTitle } from "../ui/Card";

const REPORTS = [
  { title: "Resumen ejecutivo",     desc: "KPIs globales, tendencias y comparativa",         icon: "📊", color: "var(--accent)" },
  { title: "Rendimiento de agentes",desc: "Métricas individuales y rankings",                icon: "👥", color: "#10B981" },
  { title: "Bot & IA",              desc: "Contención, intenciones, escalaciones",           icon: "🤖", color: "#8B5CF6" },
  { title: "Canales integrados",    desc: "Volumen, respuesta y tendencia por canal",        icon: "📡", color: "#F59E0B" },
  { title: "Satisfacción (CSAT)",   desc: "Puntuaciones, comentarios, evolución",            icon: "⭐", color: "#F59E0B" },
  { title: "Integraciones & APIs",  desc: "Uptime, latencias, errores por servicio",        icon: "🔗", color: "#EF4444" },
];

export function ReportsView() {
  const { data: stats } = useStats();
  const [downloading, setDownloading] = useState<string | null>(null);

  function handleCSV(title: string) {
    setDownloading(title);
    const now = new Date().toLocaleString("es-CO");
    const rows: string[][] = [
      ["Reporte Ihungo Channel", title],
      ["Generado el", now],
      [""],
      ["Métrica", "Valor", "vs Anterior"],
    ];
    if (title === "Resumen ejecutivo") {
      rows.push(
        ["Conversaciones hoy", String(stats?.today.opened ?? 1247), "+12%"],
        ["Resueltas",           String(stats?.today.resolved ?? 893), "+8.7%"],
        ["CSAT promedio",       stats?.today.csat_avg ? stats.today.csat_avg.toFixed(1) : "4.7", "+4.4%"],
        ["T. espera prom. (s)", String(stats?.today.avg_wait_seconds ?? 134), "-18%"],
        ["Agentes online",      String(stats?.agents_online ?? 5), "+25%"],
      );
    } else if (title === "Rendimiento de agentes") {
      rows.push(["Agente", "Casos", "CSAT", "T. Respuesta prom.", "Score"]);
      DEMO_AGENTS.forEach(a => rows.push([a.name, String(a.cases), String(a.csat), a.avg, String(a.score) + "%"]));
    } else if (title === "Canales integrados") {
      rows.push(["Canal", "Sesiones", "Msg. Entrada", "Msg. Salida", "T. Respuesta", "Estado"]);
      DEMO_CHANNELS.forEach(c => rows.push([c.name, String(c.sessions), String(c.msgs_in), String(c.msgs_out), c.avg_resp, c.status]));
    } else if (title === "Satisfacción (CSAT)") {
      rows.push(["Agente", "CSAT", "Casos resueltos"]);
      DEMO_AGENTS.forEach(a => rows.push([a.name, String(a.csat), String(a.resolved)]));
    } else {
      rows.push(["No hay datos específicos disponibles", "", ""], ["Use los filtros del sistema para más detalles", "", ""]);
    }
    downloadCSV(rows, `${title.replace(/\s+/g, "-").replace(/[&]/g, "y")}-${Date.now()}.csv`);
    setTimeout(() => setDownloading(null), 1200);
  }

  return (
    <div style={{ padding: "20px 24px 32px" }}>
      <PageTitle title="Reportes & Analítica" sub="Informes prediseñados · exportación CSV / PDF" />
      <div style={{ display: "grid", gridTemplateColumns: "repeat(3,1fr)", gap: 14, marginBottom: 24 }}>
        {REPORTS.map((r, i) => (
          <Card key={i} delay={i * 70} pad="20px 22px" style={{ cursor: "pointer" }}>
            <div style={{ fontSize: 28, marginBottom: 12 }}>{r.icon}</div>
            <div style={{ fontSize: 13, fontWeight: 600, color: "var(--text-1)", marginBottom: 6 }}>{r.title}</div>
            <div style={{ fontSize: 11, color: "var(--text-3)", marginBottom: 14 }}>{r.desc}</div>
            <div style={{ display: "flex", gap: 8 }}>
              <button style={{ fontSize: 10, padding: "4px 12px", borderRadius: 6, background: "var(--accent-bg)", border: "1px solid var(--border)", color: "var(--accent)", cursor: "pointer", fontFamily: "inherit" }}>Ver reporte</button>
              <button onClick={() => handleCSV(r.title)} style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 10, padding: "4px 12px", borderRadius: 6, background: downloading === r.title ? "var(--accent-bg)" : "var(--surface-alt)", border: "1px solid var(--border-subtle)", color: downloading === r.title ? "var(--accent)" : "var(--text-3)", cursor: "pointer", fontFamily: "inherit" }}>{IC.download}{downloading === r.title ? "Descargando…" : "↓ CSV"}</button>
            </div>
          </Card>
        ))}
      </div>
      <Card delay={500} pad="20px 22px">
        <SH title="Resumen de periodo" sub={stats ? "Datos reales · API conectada" : "Diciembre 2026 · comparativa con noviembre"} />
        <div style={{ display: "grid", gridTemplateColumns: "repeat(5,1fr)", gap: 16 }}>
          {[
            { label: "Conversaciones", curr: stats?.today.opened?.toString() ?? "1,247",  prev: "1,113", delta: "+12%",  color: "var(--accent)" },
            { label: "Resueltas",      curr: stats?.today.resolved?.toString() ?? "893",   prev: "821",   delta: "+8.7%", color: "#10B981" },
            { label: "CSAT prom.",     curr: stats?.today.csat_avg ? stats.today.csat_avg.toFixed(1) : "4.7", prev: "4.5", delta: "+4.4%", color: "#F59E0B" },
            { label: "T. espera",      curr: stats?.today.avg_wait_seconds != null ? fmtSeconds(stats.today.avg_wait_seconds) : "2m 14s", prev: "2m 44s", delta: "-18%", color: "#10B981" },
            { label: "Agentes online", curr: stats?.agents_online?.toString() ?? "5",       prev: "4",     delta: "+25%", color: "#8B5CF6" },
          ].map((m, i) => (
            <div key={i} style={{ textAlign: "center", padding: "14px 10px", background: "var(--surface-alt)", borderRadius: 10, border: "1px solid var(--border-subtle)" }}>
              <div style={{ fontSize: 9, color: "var(--text-4)", textTransform: "uppercase", letterSpacing: 0.8, marginBottom: 8 }}>{m.label}</div>
              <div style={{ fontSize: 20, fontWeight: 700, color: m.color, marginBottom: 4 }}>{m.curr}</div>
              <div style={{ fontSize: 9, color: "var(--text-4)" }}>vs {m.prev}</div>
              <div style={{ fontSize: 10, fontWeight: 600, color: "#10B981", marginTop: 4 }}>{m.delta}</div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
