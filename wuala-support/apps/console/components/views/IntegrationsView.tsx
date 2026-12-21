"use client";

import { DEMO_INTEGRATIONS } from "../../constants/demo-data";
import { useIntegrations, extractList, type IntegrationItem } from "../../lib/hooks";
import { Card } from "../ui/Card";
import { PageTitle } from "../ui/Card";
import { StatusDot } from "../ui/StatusDot";
import { Bar } from "../ui/Bar";
import { Spinner } from "../ui/Spinner";

export function IntegrationsView() {
  const { data: rawInts, loading } = useIntegrations();
  const realInts = rawInts ? extractList<IntegrationItem>(rawInts as { results?: IntegrationItem[] } | IntegrationItem[]) : [];
  const hasReal = realInts.length > 0;

  return (
    <div style={{ padding: "20px 24px 32px" }}>
      <PageTitle title="Integraciones & APIs" sub={hasReal ? "Integraciones reales del backend" : "Estado detallado de canales externos y servicios conectados"} />
      {loading && <Spinner />}

      {!loading && hasReal && (
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
          {realInts.map((it, i) => (
            <Card key={it.id} delay={i * 80} pad="22px 24px">
              <div style={{ display: "flex", alignItems: "center", gap: 14, marginBottom: 18 }}>
                <div style={{ width: 48, height: 48, borderRadius: 12, background: "var(--accent-bg)", border: "1px solid var(--border)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 22, color: "var(--accent)" }}>📡</div>
                <div style={{ flex: 1 }}>
                  <div style={{ fontSize: 14, fontWeight: 700, color: "var(--text-1)" }}>{it.name}</div>
                  <StatusDot st={it.is_active ? "healthy" : "error"} />
                </div>
              </div>
              <div style={{ display: "flex", justifyContent: "flex-end", gap: 8 }}>
                <button style={{ fontSize: 10, padding: "4px 12px", borderRadius: 6, background: "var(--accent-bg)", border: "1px solid var(--border)", color: "var(--accent)", cursor: "pointer", fontFamily: "inherit" }}>Ver logs</button>
                <button style={{ fontSize: 10, padding: "4px 12px", borderRadius: 6, background: "var(--surface-alt)", border: "1px solid var(--border-subtle)", color: "var(--text-3)", cursor: "pointer", fontFamily: "inherit" }}>Configurar</button>
              </div>
            </Card>
          ))}
        </div>
      )}

      {!loading && !hasReal && (
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 }}>
          {DEMO_INTEGRATIONS.map((it, i) => (
            <Card key={i} delay={i * 80} pad="22px 24px">
              <div style={{ display: "flex", alignItems: "center", gap: 14, marginBottom: 18 }}>
                <div style={{ width: 48, height: 48, borderRadius: 12, background: "var(--accent-bg)", border: "1px solid var(--border)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 22, color: "var(--accent)" }}>{it.icon}</div>
                <div style={{ flex: 1 }}>
                  <div style={{ fontSize: 14, fontWeight: 700, color: "var(--text-1)" }}>{it.name}</div>
                  <StatusDot st={it.st} />
                </div>
                <div style={{ textAlign: "right" }}>
                  <div style={{ fontSize: 9, color: "var(--text-4)" }}>Plan</div>
                  <div style={{ fontSize: 11, fontWeight: 600, color: "var(--accent)" }}>{it.plan}</div>
                </div>
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr 1fr", gap: 10, marginBottom: 16 }}>
                {[
                  { l: "Uptime",   v: `${it.up}%`,  c: "#10B981" },
                  { l: "Latencia", v: `${it.lat}ms`, c: "var(--accent)" },
                  { l: "Llamadas", v: it.calls,       c: "var(--text-1)" },
                  { l: "Error %",  v: it.errors,      c: parseFloat(it.errors) > 0.5 ? "#EF4444" : "#10B981" },
                ].map(m => (
                  <div key={m.l} style={{ textAlign: "center", padding: "8px 6px", background: "var(--surface-alt)", borderRadius: 8, border: "1px solid var(--border-subtle)" }}>
                    <div style={{ fontSize: 14, fontWeight: 700, color: m.c }}>{m.v}</div>
                    <div style={{ fontSize: 8, color: "var(--text-4)", marginTop: 2 }}>{m.l}</div>
                  </div>
                ))}
              </div>
              <Bar value={it.up} color={it.st === "healthy" ? "#10B981" : "#F59E0B"} delay={i * 80 + 200} />
              <div style={{ display: "flex", justifyContent: "flex-end", marginTop: 12, gap: 8 }}>
                <button style={{ fontSize: 10, padding: "4px 12px", borderRadius: 6, background: "var(--accent-bg)", border: "1px solid var(--border)", color: "var(--accent)", cursor: "pointer", fontFamily: "inherit" }}>Ver logs</button>
                <button style={{ fontSize: 10, padding: "4px 12px", borderRadius: 6, background: "var(--surface-alt)", border: "1px solid var(--border-subtle)", color: "var(--text-3)", cursor: "pointer", fontFamily: "inherit" }}>Configurar</button>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
