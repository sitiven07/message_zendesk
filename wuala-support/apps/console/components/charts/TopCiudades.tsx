"use client";

import { useEffect, useState } from "react";
import { COL_CITIES, MAX_CITY_MSGS } from "../../constants/demo-data";
import { Card } from "../ui/Card";
import { SH } from "../ui/Card";

function cityHeatColor(msgs: number): string {
  const t = msgs / MAX_CITY_MSGS;
  if (t > 0.8) return "#0C4A6E";
  if (t > 0.6) return "#0369A1";
  if (t > 0.4) return "#0891B2";
  if (t > 0.2) return "#22D3EE";
  return "#67E8F9";
}

export function TopCiudades() {
  const [hov, setHov] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const t = setTimeout(() => setReady(true), 450);
    return () => clearTimeout(t);
  }, []);
  const total = COL_CITIES.reduce((s, c) => s + c.msgs, 0);

  return (
    <Card pad="20px 22px" delay={560}>
      <SH title="Ciudades · Colombia" sub="Volumen de mensajes este mes" />
      <div style={{ display: "flex", flexDirection: "column", gap: 11 }}>
        {COL_CITIES.map((c, i) => {
          const pct = Math.round((c.msgs / total) * 100);
          const col = cityHeatColor(c.msgs);
          const isHov = hov === c.city;
          return (
            <div
              key={c.city}
              onMouseEnter={() => setHov(c.city)}
              onMouseLeave={() => setHov(null)}
              style={{ opacity: hov && !isHov ? 0.45 : 1, transition: "opacity 0.15s", cursor: "default" }}
            >
              <div style={{ display: "flex", alignItems: "center", gap: 9, marginBottom: 5 }}>
                <span style={{ fontSize: 11, fontWeight: 700, color: "var(--text-4)", width: 16, textAlign: "right", flexShrink: 0 }}>{i + 1}</span>
                <div style={{ width: 8, height: 8, borderRadius: "50%", background: col, boxShadow: `0 0 5px ${col}`, flexShrink: 0 }} />
                <span style={{ fontSize: 13, fontWeight: isHov ? 700 : 500, color: "var(--text-1)", flex: 1 }}>{c.city}</span>
                <span style={{ fontSize: 11, color: "var(--text-3)", minWidth: 28, textAlign: "right" }}>{pct}%</span>
                <span style={{ fontSize: 13, fontWeight: 700, color: col, minWidth: 36, textAlign: "right" }}>{c.msgs.toLocaleString()}</span>
              </div>
              <div style={{ height: 6, background: "var(--surface-alt2)", borderRadius: 4, overflow: "hidden", marginLeft: 33 }}>
                <div
                  style={{
                    height: "100%",
                    borderRadius: 4,
                    background: `linear-gradient(90deg,${col}70,${col})`,
                    width: ready ? `${(c.msgs / MAX_CITY_MSGS) * 100}%` : "0%",
                    transition: `width 0.9s cubic-bezier(0.4,0,0.2,1) ${i * 80}ms`,
                    boxShadow: `0 0 6px ${col}50`,
                  }}
                />
              </div>
            </div>
          );
        })}
      </div>
      <div style={{ marginTop: 16, paddingTop: 12, borderTop: "1px solid var(--border-subtle)", display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="var(--text-4)" strokeWidth="2" strokeLinecap="round">
            <polygon points="1 6 1 22 8 18 16 22 23 18 23 2 16 6 8 2 1 6" />
          </svg>
          <span style={{ fontSize: 11, color: "var(--text-4)" }}>9 ciudades · Colombia</span>
        </div>
        <span style={{ fontSize: 15, fontWeight: 800, color: "var(--text-1)" }}>
          {total.toLocaleString()} <span style={{ fontSize: 11, fontWeight: 400, color: "var(--text-4)" }}>msgs</span>
        </span>
      </div>
    </Card>
  );
}
