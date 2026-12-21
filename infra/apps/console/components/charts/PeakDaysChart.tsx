"use client";

import { useEffect, useState } from "react";
import { PEAK_DAYS } from "../../constants/demo-data";
import { Card } from "../ui/Card";
import { SH } from "../ui/Card";

function barColor(d: { msgs: number; wk: boolean }, maxMsgs: number): string {
  if (!d.wk) return "#A78BFA";
  const t = d.msgs / maxMsgs;
  if (t > 0.9) return "#EA580C";
  if (t > 0.7) return "#F97316";
  return "#FB923C";
}

export function PeakDaysChart() {
  const [hovDay, setHovDay] = useState<string | null>(null);
  const [vis, setVis] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setVis(true), 400);
    return () => clearTimeout(t);
  }, []);
  const maxMsgs = Math.max(...PEAK_DAYS.map(d => d.msgs));
  const W = 300, H = 130, padX = 18, padY = 14;
  const barW = (W - padX * 2) / PEAK_DAYS.length;

  return (
    <Card pad="20px 22px" delay={640}>
      <SH title="Días con más actividad" sub="Picos de conversaciones · semana actual" />
      <svg width="100%" viewBox={`0 0 ${W} ${H + 32}`} style={{ overflow: "visible" }} aria-label="Gráfico de barras de mensajes por día">
        {[0, 0.5, 1].map((t, i) => {
          const y = padY + (1 - t) * (H - padY * 2);
          return (
            <g key={i}>
              <line x1={padX} y1={y} x2={W - padX} y2={y} stroke="var(--border-subtle)" strokeWidth="1" />
              <text x={padX - 4} y={y + 3} textAnchor="end" fontSize="8" fill="var(--text-4)">{Math.round(t * maxMsgs)}</text>
            </g>
          );
        })}
        {PEAK_DAYS.map((d, i) => {
          const barH = vis ? (d.msgs / maxMsgs) * (H - padY * 2) : 0;
          const x = padX + i * barW + barW * 0.18;
          const bw = barW * 0.64;
          const y = padY + (H - padY * 2) - barH;
          const col = barColor(d, maxMsgs);
          const isHov = hovDay === d.day;
          return (
            <g key={d.day} onMouseEnter={() => setHovDay(d.day)} onMouseLeave={() => setHovDay(null)} style={{ cursor: "pointer" }}>
              <rect
                x={x} y={y} width={bw} height={Math.max(barH, 2)} rx="4"
                fill={col} opacity={isHov ? 1 : 0.82}
                style={{ transition: `y 0.9s cubic-bezier(0.4,0,0.2,1) ${i * 60}ms,height 0.9s cubic-bezier(0.4,0,0.2,1) ${i * 60}ms` }}
              />
              {isHov && <text x={x + bw / 2} y={y - 5} textAnchor="middle" fontSize="9" fill={col} fontWeight="700">{d.msgs}</text>}
              <text x={x + bw / 2} y={H + padY + 10} textAnchor="middle" fontSize="9.5" fill={d.wk ? "var(--text-3)" : "#A78BFA"} fontWeight={isHov ? 700 : 400}>{d.day}</text>
              {d.msgs === maxMsgs && <text x={x + bw / 2} y={y - 14} textAnchor="middle" fontSize="8" fill={col}>🔥</text>}
            </g>
          );
        })}
      </svg>
      <div style={{ display: "flex", gap: 16, marginTop: 4, fontSize: 9, color: "var(--text-4)" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
          <div style={{ width: 12, height: 4, borderRadius: 2, background: "#F97316" }} /> Día laboral
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
          <div style={{ width: 12, height: 4, borderRadius: 2, background: "#A78BFA" }} /> Fin de semana
        </div>
        <div style={{ marginLeft: "auto", fontStyle: "italic" }}>
          {hovDay ? `${PEAK_DAYS.find(d => d.day === hovDay)?.msgs} mensajes` : "Pasa el cursor"}
        </div>
      </div>
    </Card>
  );
}
