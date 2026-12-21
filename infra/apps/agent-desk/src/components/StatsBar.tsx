import { useEffect, useState } from "react";
import { api, logout } from "../api";
import { useDesk } from "../useDesk";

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
        .then((s) => alive && setStats(s))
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

  return (
    <header className="topbar">
      <div className="brand">
        <span>
          <svg width="16" height="16" viewBox="0 0 16 16" fill="none">
            <path d="M2 10 Q5 4 8 8 Q11 12 14 6" stroke="#fff" strokeWidth="2" strokeLinecap="round" fill="none"/>
            <circle cx="14" cy="6" r="2" fill="#22d3ee"/>
          </svg>
        </span>
        ihungo channel
      </div>
      <div className="kpis">
        <Kpi label="En cola" value={stats?.by_status.queued ?? 0} warn={(stats?.by_status.queued ?? 0) > 5} />
        <Kpi label="Con agente" value={stats?.by_status.assigned ?? 0} />
        <Kpi label="Con bot" value={stats?.by_status.bot ?? 0} />
        <Kpi label="Resueltos hoy" value={t?.resolved ?? 0} />
        <Kpi label="Resueltos por bot" value={botRate == null ? "—" : `${botRate}%`} />
        <Kpi
          label="Espera prom."
          value={t?.avg_wait_seconds == null ? "—" : `${Math.round(t.avg_wait_seconds / 60)} min`}
        />
        <Kpi label="CSAT hoy" value={t?.csat_avg == null ? "—" : t.csat_avg.toFixed(1)} />
        <Kpi label="Agentes en línea" value={stats?.agents_online ?? 0} />
      </div>
      <div className="me">
        <span className={`conn conn-${state.socket}`} title={`Conexión: ${state.socket}`} />
        {me && (
          <>
            <span className="me-name">
              {me.name} · N{me.level}
            </span>
            <select
              value={me.status}
              onChange={(e) => actions.setStatus(e.target.value)}
              className={`status-${me.status}`}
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
    <div className={`kpi ${warn ? "warn" : ""}`}>
      <strong>{value}</strong>
      <span>{label}</span>
    </div>
  );
}
