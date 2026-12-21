"use client";

import { useEffect, useState } from "react";
import { DEMO_CHANNELS, DEMO_INTEGRATIONS, DEMO_JOURNEYS, WA_H, WEB_H, MSG_H, EML_H } from "../../constants/demo-data";
import { useStats, fmtSeconds } from "../../lib/hooks";
import { buildPath } from "../../lib/utils";
import { Card } from "../ui/Card";
import { SH, PageTitle } from "../ui/Card";
import { Gauge } from "../ui/Gauge";
import { ChannelChip } from "../ui/ChannelChip";
import { StatusDot } from "../ui/StatusDot";
import { TopCiudades } from "../charts/TopCiudades";
import { PeakDaysChart } from "../charts/PeakDaysChart";

const SERIES = [
  { label: "WhatsApp",   data: WA_H,  color: "#F97316" },
  { label: "Web Widget", data: WEB_H, color: "#14B8A6" },
  { label: "Messenger",  data: MSG_H, color: "#A78BFA" },
  { label: "Email",      data: EML_H, color: "#FBBF24" },
];
const W = 420, H = 160;

export function PanelView() {
  const { data: stats } = useStats();
  const [chartReady, setChartReady] = useState(false);
  const [journeyVis, setJourneyVis] = useState(false);
  const [tblReady, setTblReady] = useState(false);
  const [nowHour, setNowHour] = useState(0);
  const [tip, setTip] = useState<{ x: number; h: number } | null>(null);

  useEffect(() => {
    const t1 = setTimeout(() => setChartReady(true), 350);
    const t2 = setTimeout(() => setJourneyVis(true), 300);
    const t3 = setTimeout(() => setTblReady(true), 400);
    setNowHour(new Date().getHours());
    return () => { clearTimeout(t1); clearTimeout(t2); clearTimeout(t3); };
  }, []);

  const paths = SERIES.map(s => buildPath(s.data, W, H, 20, 12));
  const opened = stats?.today.opened ?? 1247;
  const resolved = stats?.today.resolved ?? 893;
  const botRes = stats?.today.resolved_by_bot ?? 0;
  const botRate = resolved > 0 ? Math.round((botRes / resolved) * 100) : 68;
  const avgWait = stats?.today.avg_wait_seconds;
  const agentsOnline = stats?.agents_online ?? 0;
  const isLive = !!stats;

  return (
    <div style={{ padding: "20px 24px 32px" }}>
      <PageTitle title="Panel General" sub={isLive ? "Datos en tiempo real del backend · API conectada" : "Visión consolidada · métricas en tiempo real"} />
      {isLive && (
        <div style={{ display: "inline-flex", alignItems: "center", gap: 6, marginBottom: 16, padding: "4px 12px", borderRadius: 20, background: "rgba(16,185,129,0.12)", border: "1px solid rgba(16,185,129,0.25)", fontSize: 10, color: "#10B981", fontWeight: 600 }}>
          <div style={{ width: 6, height: 6, borderRadius: "50%", background: "#10B981", animation: "pulse 2s infinite" }} />
          API Conectada · Tiempo real
        </div>
      )}

      {/* KPIs */}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(5,1fr)", gap: 12, marginBottom: 18 }}>
        {[
          { label: "Interacciones hoy",  main: opened.toLocaleString(),   delta: 12.4, visual: <Gauge value={Math.min(100, Math.round(opened / 20))} color="var(--accent)" />, accent: "var(--accent)" },
          { label: "T. espera promedio", main: avgWait != null ? fmtSeconds(avgWait) : "2m 14s", sub: "Tiempo en cola", visual: <Gauge value={avgWait != null ? Math.max(0, 100 - Math.round(avgWait / 3)) : 82} color="#10B981" />, accent: "#10B981" },
          { label: "Resueltas hoy",      main: resolved.toString(), sub: opened > 0 ? `${Math.round(resolved / opened * 100)}%` : "98.4%", visual: <Gauge value={opened > 0 ? Math.round(resolved / opened * 100) : 98} color="var(--accent)" />, accent: "var(--accent)" },
          { label: "Contención bot",     main: `${botRate}%`, sub: "IA activa", visual: <Gauge value={botRate} color="#A78BFA" />, accent: "#A78BFA" },
          { label: "Agentes en línea",   main: isLive ? agentsOnline.toString() : "5", sub: "disponibles", visual: <Gauge value={isLive ? Math.min(100, agentsOnline * 20) : 60} color="#F59E0B" />, accent: "#F59E0B" },
        ].map((k, i) => (
          <Card key={i} delay={80 + i * 70} pad="18px 20px" style={{ position: "relative", overflow: "hidden" }}>
            <div style={{ position: "absolute", top: 0, left: 0, right: 0, height: 2, background: `linear-gradient(90deg,transparent,${k.accent}55,transparent)` }} />
            <div style={{ fontSize: 11, color: "var(--text-3)", letterSpacing: 1, textTransform: "uppercase", marginBottom: 8 }}>{k.label}</div>
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8 }}>
              <div>
                <div style={{ fontSize: 26, fontWeight: 700, color: "var(--text-1)", lineHeight: 1.1, letterSpacing: -0.8 }}>{k.main}</div>
                {"sub" in k && k.sub && <div style={{ fontSize: 10, color: "var(--text-3)", marginTop: 4 }}>{k.sub}</div>}
                {"delta" in k && k.delta != null && (
                  <div style={{ fontSize: 10, fontWeight: 600, marginTop: 6, display: "inline-block", padding: "2px 7px", borderRadius: 20, background: k.delta >= 0 ? "rgba(16,185,129,0.14)" : "rgba(239,68,68,0.14)", color: k.delta >= 0 ? "#10B981" : "#EF4444" }}>
                    {k.delta >= 0 ? "▲" : "▼"} {Math.abs(k.delta)}% vs ayer
                  </div>
                )}
              </div>
              {k.visual}
            </div>
          </Card>
        ))}
      </div>

      {/* Channel table + integrations */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 420px", gap: 14, marginBottom: 14 }}>
        <Card delay={300} pad="18px 20px">
          <SH title="Rendimiento por canal (en vivo)" sub="Sesiones activas · volumen · tendencia"
            right={<div style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 10, color: "var(--accent)", padding: "3px 10px", borderRadius: 20, background: "var(--accent-bg)", border: "1px solid var(--border)" }}><div style={{ width: 6, height: 6, borderRadius: "50%", background: "#10B981", animation: "pulse 1.5s infinite" }} />En vivo</div>}
          />
          <table style={{ width: "100%", borderCollapse: "collapse" }}>
            <thead><tr style={{ borderBottom: "1px solid var(--border-subtle)" }}>
              {["Canal", "Sesiones", "Vol. en vivo", "Tendencia"].map(h => <th key={h} style={{ padding: "6px 8px", textAlign: "left", fontSize: 11, color: "var(--text-4)", fontWeight: 500, letterSpacing: 0.8, textTransform: "uppercase" }}>{h}</th>)}
            </tr></thead>
            <tbody>
              {DEMO_CHANNELS.map((ch, i) => (
                <tr key={ch.id} style={{ borderBottom: "1px solid var(--surface-row)", opacity: tblReady ? 1 : 0, transform: tblReady ? "none" : "translateX(-16px)", transition: `opacity 0.4s ease ${i * 70}ms,transform 0.4s ease ${i * 70}ms` }}>
                  <td style={{ padding: "11px 8px" }}><ChannelChip name={ch.name} color={ch.color} /></td>
                  <td style={{ padding: "11px 8px" }}><span style={{ fontSize: 18, fontWeight: 700, color: "var(--text-1)" }}>{ch.pct}%</span> <span style={{ fontSize: 10, color: "var(--text-3)" }}>({ch.sessions})</span></td>
                  <td style={{ padding: "11px 8px" }}><span style={{ fontSize: 12, fontWeight: 600, color: ch.delta >= 0 ? "#10B981" : "#EF4444" }}>{ch.delta >= 0 ? "+" : ""}{ch.delta}%</span></td>
                  <td style={{ padding: "11px 8px", width: 160 }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                      <div style={{ flex: 1, height: 6, background: "var(--surface-alt2)", borderRadius: 3, overflow: "hidden" }}>
                        <div style={{ height: "100%", borderRadius: 3, background: `linear-gradient(90deg,${ch.color}88,${ch.color})`, width: tblReady ? `${ch.bar}%` : "0%", transition: `width 1s cubic-bezier(0.4,0,0.2,1) ${i * 80 + 400}ms`, boxShadow: `0 0 7px ${ch.color}50` }} />
                      </div>
                      <span style={{ fontSize: 10, color: "var(--text-3)", width: 28 }}>{ch.bar}%</span>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
        <Card delay={380} pad="18px 20px">
          <SH title="Estado de integraciones" sub="APIs · canales externos" />
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {DEMO_INTEGRATIONS.map((it, i) => (
              <div key={i} style={{ display: "flex", alignItems: "center", gap: 10, padding: "10px 12px", background: "var(--surface-alt)", border: "1px solid var(--border-subtle)", borderRadius: 9, animation: `fadeInUp 0.4s ease ${i * 70 + 200}ms both` }}>
                <div style={{ width: 32, height: 32, borderRadius: 8, background: "var(--accent-bg)", border: "1px solid var(--border)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 14, color: "var(--accent)", flexShrink: 0 }}>{it.icon}</div>
                <div style={{ flex: 1 }}>
                  <div style={{ fontSize: 11, fontWeight: 500, color: "var(--text-1)" }}>{it.name}</div>
                  <div style={{ fontSize: 9, color: "var(--text-4)", marginTop: 1 }}>{it.calls} hoy · {it.lat}ms</div>
                </div>
                <StatusDot st={it.st} />
              </div>
            ))}
          </div>
        </Card>
      </div>

      {/* Journey + Hourly chart */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 460px", gap: 14 }}>
        <Card delay={440} pad="18px 20px">
          <SH title="Últimos viajes de cliente (timeline)" sub="Recorridos omnicanal · en vivo"
            right={<div style={{ display: "flex", alignItems: "center", gap: 5 }}><div style={{ width: 6, height: 6, borderRadius: "50%", background: "#10B981", animation: "pulse 1.5s infinite" }} /><span style={{ fontSize: 9, color: "#10B981" }}>En vivo</span></div>}
          />
          {DEMO_JOURNEYS.map((j, i) => {
            const statusCfg: Record<string, { bg: string; color: string }> = {
              Completado: { bg: "rgba(16,185,129,0.14)", color: "#10B981" },
              Activo:     { bg: "rgba(249,115,22,0.14)",  color: "#F97316" },
              Procesado:  { bg: "rgba(251,191,36,0.14)",  color: "#D97706" },
            };
            const sc = statusCfg[j.status] ?? statusCfg.Procesado;
            return (
              <div key={i} style={{ display: "flex", alignItems: "center", gap: 14, padding: "13px 0", borderBottom: i < DEMO_JOURNEYS.length - 1 ? "1px solid var(--surface-row)" : "none", opacity: journeyVis ? 1 : 0, transform: journeyVis ? "none" : "translateX(-18px)", transition: `opacity 0.4s ease ${i * 70}ms,transform 0.4s ease ${i * 70}ms` }}>
                <div style={{ width: 44, height: 44, borderRadius: 14, background: `${j.color}16`, border: `1.5px solid ${j.color}38`, display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0 }}>
                  <svg width="26" height="26" viewBox="0 0 24 28" fill={j.color} aria-hidden="true">
                    {j.gender === "f" ? (
                      <>
                        <path d="M6,8 Q4,14 5,22" stroke={j.color} strokeWidth="2.8" fill="none" strokeLinecap="round" opacity="0.65" />
                        <path d="M18,8 Q20,14 19,22" stroke={j.color} strokeWidth="2.8" fill="none" strokeLinecap="round" opacity="0.65" />
                        <path d="M7,3 Q7,-1 12,-1 Q17,-1 17,3" fill={j.color} opacity="0.75" />
                        <circle cx="12" cy="7" r="5.5" />
                        <rect x="10.5" y="12" width="3" height="2.5" opacity="0.7" />
                        <path d="M9,14 L5,27 L19,27 L15,14 Z" opacity="0.85" />
                      </>
                    ) : (
                      <>
                        <circle cx="12" cy="6.5" r="5.5" />
                        <path d="M6.5,4 Q7,0 12,0 Q17,0 17.5,4" fill={j.color} opacity="0.5" />
                        <rect x="10.5" y="11.5" width="3" height="2" opacity="0.7" />
                        <path d="M7,14 L6,22 L10,22 L10,27 L14,27 L14,22 L18,22 L17,14 Q14.5,12.5 12,12.5 Q9.5,12.5 7,14Z" opacity="0.85" />
                        <path d="M7,14 L4,20" stroke={j.color} strokeWidth="2.5" strokeLinecap="round" fill="none" />
                        <path d="M17,14 L20,20" stroke={j.color} strokeWidth="2.5" strokeLinecap="round" fill="none" />
                      </>
                    )}
                  </svg>
                </div>
                <div style={{ width: 72, flexShrink: 0 }}>
                  <span style={{ fontSize: 13, fontWeight: 600, color: "var(--text-1)" }}>{j.name}</span>
                </div>
                <div style={{ flex: 1, display: "flex", alignItems: "center", overflow: "hidden", gap: 0 }}>
                  {j.path.map((step, si) => {
                    const isLast = si === j.path.length - 1;
                    return (
                      <div key={si} style={{ display: "flex", alignItems: "center" }}>
                        {si > 0 && (
                          <div style={{ position: "relative", width: 20, height: 12, flexShrink: 0, display: "flex", alignItems: "center" }}>
                            <div style={{ width: "100%", height: 2, background: `linear-gradient(90deg,${j.color}30,${j.color}${isLast ? "80" : "30"})`, borderRadius: 1 }} />
                            <div style={{ position: "absolute", right: 0, width: 5, height: 5, borderTop: `2px solid ${j.color}${isLast ? "80" : "40"}`, borderRight: `2px solid ${j.color}${isLast ? "80" : "40"}`, transform: "rotate(45deg) translate(-1px,-1px)" }} />
                          </div>
                        )}
                        <div style={{ padding: "4px 10px", borderRadius: 6, background: isLast ? `${j.color}18` : "var(--surface-alt)", border: `1px solid ${isLast ? j.color + "40" : "var(--border-subtle)"}`, display: "flex", alignItems: "center", gap: 4, flexShrink: 0, boxShadow: isLast ? `0 0 8px ${j.color}20` : "none" }}>
                          <div style={{ width: 5, height: 5, borderRadius: "50%", background: isLast ? j.color : "var(--text-4)", flexShrink: 0, boxShadow: isLast ? `0 0 4px ${j.color}` : "none" }} />
                          <span style={{ fontSize: 11, color: isLast ? j.color : "var(--text-3)", whiteSpace: "nowrap", fontWeight: isLast ? 600 : 400 }}>{step}</span>
                        </div>
                      </div>
                    );
                  })}
                </div>
                <span style={{ padding: "4px 12px", borderRadius: 20, background: sc.bg, color: sc.color, fontSize: 11, fontWeight: 600, flexShrink: 0, letterSpacing: 0.2 }}>{j.status}</span>
              </div>
            );
          })}
        </Card>

        <Card delay={500} pad="18px 20px">
          <SH title="Volumen por canal · hora" sub="Hoy — todos los canales" right={<span style={{ fontSize: 9, color: "var(--text-4)" }}>ahora: {nowHour}h</span>} />
          <div style={{ display: "flex", gap: 12, flexWrap: "wrap", marginBottom: 10 }}>
            {SERIES.map(s => <div key={s.label} style={{ display: "flex", alignItems: "center", gap: 5 }}><div style={{ width: 20, height: 2, background: s.color, boxShadow: `0 0 4px ${s.color}` }} /><span style={{ fontSize: 9, color: "var(--text-2)" }}>{s.label}</span></div>)}
          </div>
          <svg width="100%" viewBox={`0 0 ${W} ${H + 22}`} style={{ overflow: "visible" }} onMouseLeave={() => setTip(null)}>
            <defs>
              {SERIES.map(s => <linearGradient key={s.label} id={`hg${s.color.slice(1)}`} x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={s.color} stopOpacity="0.2" /><stop offset="100%" stopColor={s.color} stopOpacity="0" /></linearGradient>)}
              <clipPath id="hC"><rect x="0" y="0" height={H} width={chartReady ? W : 0} style={{ transition: "width 1.6s cubic-bezier(0.4,0,0.2,1)" }} /></clipPath>
            </defs>
            {[0, 0.5, 1].map((t, i) => { const y = 12 + (1 - t) * (H - 24); return (<g key={i}><line x1={20} y1={y} x2={W - 20} y2={y} stroke="var(--border-subtle)" strokeWidth="1" /><text x={16} y={y + 3} textAnchor="end" fontSize="8" fill="var(--text-4)">{Math.round(t * 48)}</text></g>); })}
            {[0, 4, 8, 12, 16, 20, 24].map(h => <text key={h} x={20 + (h / 24) * (W - 40)} y={H + 16} textAnchor="middle" fontSize="8" fill="var(--text-4)">{h}h</text>)}
            {nowHour > 0 && <line x1={20 + (Math.min(nowHour, 24) / 24) * (W - 40)} y1={12} x2={20 + (Math.min(nowHour, 24) / 24) * (W - 40)} y2={H - 12} stroke="var(--accent)" strokeOpacity="0.3" strokeWidth="1" strokeDasharray="3 3" />}
            <g clipPath="url(#hC)">
              {SERIES.map((s, si) => <path key={s.label} d={paths[si].area} fill={`url(#hg${s.color.slice(1)})`} />)}
              {SERIES.map((s, si) => <path key={s.label} d={paths[si].line} fill="none" stroke={s.color} strokeWidth="1.8" strokeLinejoin="round" />)}
            </g>
            {WA_H.map((_, hi) => { const x = 20 + (hi / 24) * (W - 40); return (<rect key={hi} x={x - 9} y={0} width={18} height={H} fill="transparent" style={{ cursor: "crosshair" }} onMouseEnter={() => setTip({ x, h: hi })} />); })}
            {tip && (() => { const vals = SERIES.map(s => ({ label: s.label, v: s.data[tip.h] ?? 0, color: s.color })); const tw = 112, th = 14 + vals.length * 16; const tx = tip.x + tw + 20 > W ? tip.x - tw - 8 : tip.x + 8; return (<g><line x1={tip.x} y1={12} x2={tip.x} y2={H - 12} stroke="var(--accent)" strokeOpacity="0.4" strokeWidth="1" strokeDasharray="3 3" /><rect x={tx} y={10} width={tw} height={th} rx="6" fill="var(--surface-nav)" stroke="var(--border)" strokeWidth="1" /><text x={tx + 8} y={22} fontSize="9" fill="var(--text-3)">{tip.h}:00h</text>{vals.map((v, vi) => (<g key={vi}><circle cx={tx + 12} cy={30 + vi * 16} r="3" fill={v.color} /><text x={tx + 20} y={34 + vi * 16} fontSize="9" fill="var(--text-1)">{v.label}</text><text x={tx + tw - 8} y={34 + vi * 16} fontSize="9" fill="var(--text-1)" fontWeight="600" textAnchor="end">{v.v}</text></g>))}</g>); })()}
          </svg>
        </Card>
      </div>

      {/* Mapa de calor Colombia + días pico */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 14, marginTop: 14 }}>
        <TopCiudades />
        <PeakDaysChart />
      </div>
    </div>
  );
}
