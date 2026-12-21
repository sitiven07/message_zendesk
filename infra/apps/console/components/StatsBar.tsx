"use client";
import { useEffect, useState } from "react";
import { api, logout } from "../lib/api";
import { useDesk } from "../lib/useDesk";

interface Stats {
  by_status: Record<string, number>;
  today: {
    opened: number;
    resolved: number;
    resolved_by_bot: number;
    escalated: number;
    avg_wait_seconds: number | null;
    csat_avg: number | null;
  };
  agents_online: number;
}

export function StatsBar() {
  const { state, actions } = useDesk();
  const [stats, setStats] = useState<Stats | null>(null);

  useEffect(() => {
    let alive = true;
    const load = () =>
      api<Stats>("/api/stats/")
        .then((s) => { if (alive) setStats(s); })
        .catch(() => undefined);
    load();
    const t = window.setInterval(load, 30000);
    return () => {
      alive = false;
      window.clearInterval(t);
    };
  }, []);

  const me = state.me;
  const t = stats?.today;
  const botRate = t && t.resolved ? Math.round((t.resolved_by_bot / t.resolved) * 100) : null;
  const queued = stats?.by_status.queued ?? 0;

  return (
    <header className="topbar">
      <div className="brand" style={{ display: "flex", alignItems: "center", gap: 10 }}>
        <svg width="28" height="28" viewBox="0 0 48 48" fill="none" aria-label="Ihungo Channel logo">
          <defs>
            <linearGradient id="slg" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stopColor="#22D3EE"/>
              <stop offset="100%" stopColor="#6366F1"/>
            </linearGradient>
            <filter id="sglow"><feGaussianBlur stdDeviation="1.5" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
          </defs>
          <path d="M5 24 Q11 13 17 24 Q23 35 29 24 Q35 13 43 24" stroke="url(#slg)" strokeWidth="3" strokeLinecap="round" fill="none" filter="url(#sglow)"/>
          <path d="M5 32 Q11 21 17 32 Q23 43 29 32 Q35 21 43 32" stroke="url(#slg)" strokeWidth="1.8" strokeLinecap="round" fill="none" opacity="0.4"/>
          <circle cx="24" cy="24" r="3" fill="#22D3EE" filter="url(#sglow)"/>
        </svg>
        <span style={{ fontWeight: 700, fontSize: 14, letterSpacing: "-0.3px" }}>
          ihungo <em style={{ fontStyle: "normal", color: "#22D3EE" }}>channel</em>
        </span>
        <a href="/dashboard" style={{
          marginLeft: 12, fontSize: 10, padding: "3px 10px", borderRadius: 6,
          border: "1px solid rgba(34,211,238,0.22)", color: "#22D3EE",
          textDecoration: "none", fontWeight: 500,
        }}>Dashboard ↗</a>
      </div>

      <div className="kpis">
        <Kpi label="En cola" value={queued} warn={queued > 5} />
        <Kpi label="Con agente" value={stats?.by_status.assigned ?? 0} />
        <Kpi label="Con bot" value={stats?.by_status.bot ?? 0} />
        <Kpi label="Resueltos hoy" value={t?.resolved ?? 0} />
        <Kpi label="Bot %" value={botRate == null ? "—" : `${botRate}%`} />
        <Kpi
          label="Espera prom."
          value={t?.avg_wait_seconds == null ? "—" : `${Math.round(t.avg_wait_seconds / 60)} min`}
        />
        <Kpi label="CSAT" value={t?.csat_avg == null ? "—" : t.csat_avg.toFixed(1)} />
        <Kpi label="En línea" value={stats?.agents_online ?? 0} />
      </div>

      <div className="me">
        <span className={`conn conn-${state.socket}`} title={`WebSocket: ${state.socket}`} />
        {me && (
          <>
            <span className="me-name">
              {me.name}
              <em className="me-level">N{me.level}</em>
            </span>
            <select
              value={me.status}
              onChange={(e) => actions.setStatus(e.target.value)}
              className={`status-select status-${me.status}`}
            >
              <option value="online">● Disponible</option>
              <option value="away">● Ausente</option>
              <option value="offline">● Desconectado</option>
            </select>
          </>
        )}
        <button className="btn ghost" onClick={logout}>
          Salir
        </button>
      </div>
    </header>
  );
}

function Kpi({ label, value, warn }: { label: string; value: number | string; warn?: boolean }) {
  return (
    <div className={`kpi${warn ? " warn" : ""}`}>
      <strong>{value}</strong>
      <span>{label}</span>
    </div>
  );
}
