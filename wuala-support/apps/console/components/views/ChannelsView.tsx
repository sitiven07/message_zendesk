"use client";

import { useState } from "react";
import { DEMO_CHANNELS } from "../../constants/demo-data";
import { useChannels, extractList, type ChannelItem } from "../../lib/hooks";
import { Card } from "../ui/Card";
import { PageTitle } from "../ui/Card";
import { StatusDot } from "../ui/StatusDot";
import { Bar } from "../ui/Bar";
import { Spinner } from "../ui/Spinner";
import { SlideOver } from "../layout/SlideOver";
import { FormRow } from "../forms/FormRow";
import { FormInput } from "../forms/FormInput";
import { FormToggle } from "../forms/FormToggle";

const CHANNEL_ICONS: Record<string, string> = { whatsapp: "💬", web: "🌐", widget: "🌐", messenger: "📱", email: "✉️" };
const DEMO_ICONS: Record<string, string> = { wa: "💬", web: "🌐", msg: "📱", eml: "✉️" };

export function ChannelsView() {
  const { data: rawChannels, loading } = useChannels();
  const realChs = rawChannels ? extractList<ChannelItem>(rawChannels as { results?: ChannelItem[] } | ChannelItem[]) : [];
  const hasReal = realChs.length > 0;

  const [configCh, setConfigCh] = useState<string | null>(null);
  const [cfgName, setCfgName] = useState("");
  const [cfgWh, setCfgWh] = useState("https://");
  const [cfgActive, setCfgActive] = useState(true);
  const [cfgNotif, setCfgNotif] = useState(true);
  const [cfgSaved, setCfgSaved] = useState(false);

  function openConfig(name: string, active: boolean) {
    setCfgName(name); setCfgActive(active); setCfgWh("https://"); setCfgSaved(false); setConfigCh(name);
  }
  function saveConfig() { setCfgSaved(true); setTimeout(() => setCfgSaved(false), 2000); }

  return (
    <div style={{ padding: "20px 24px 32px" }}>
      {configCh && (
        <SlideOver title={`Configurar · ${configCh}`} sub="Ajustes del canal de comunicación" onClose={() => setConfigCh(null)}>
          <FormRow label="Nombre del canal"><FormInput value={cfgName} onChange={setCfgName} placeholder="Nombre visible" /></FormRow>
          <FormRow label="Webhook URL entrante"><FormInput value={cfgWh} onChange={setCfgWh} placeholder="https://api.ejemplo.com/webhook" /></FormRow>
          <FormRow label="Estado y notificaciones">
            <FormToggle label="Canal activo" desc="Recibe y envía mensajes" value={cfgActive} onChange={setCfgActive} />
            <FormToggle label="Notificaciones" desc="Alertas cuando hay fallas" value={cfgNotif} onChange={setCfgNotif} />
          </FormRow>
          <FormRow label="Token de autenticación">
            <FormInput value="" onChange={() => { }} placeholder="wst_••••••••••••••" type="password" />
          </FormRow>
          <div style={{ display: "flex", gap: 10, marginTop: 8 }}>
            <button onClick={saveConfig} style={{ flex: 1, padding: "10px", borderRadius: 8, border: "none", background: "var(--accent)", color: "#0b1120", fontWeight: 700, fontSize: 12, cursor: "pointer", fontFamily: "inherit" }}>{cfgSaved ? "✓ Guardado" : "Guardar cambios"}</button>
            <button onClick={() => setConfigCh(null)} style={{ padding: "10px 16px", borderRadius: 8, border: "1px solid var(--border)", background: "none", color: "var(--text-3)", fontSize: 12, cursor: "pointer", fontFamily: "inherit" }}>Cancelar</button>
          </div>
        </SlideOver>
      )}

      <PageTitle title="Canales Integrados" sub={hasReal ? "Canales reales del backend" : "Gestión y rendimiento de cada canal de comunicación"} />
      {loading && <Spinner />}

      {!loading && hasReal && (
        <div style={{ display: "grid", gridTemplateColumns: "repeat(3,1fr)", gap: 16, marginBottom: 20 }}>
          {realChs.map((ch, i) => (
            <Card key={ch.id} delay={i * 80} pad="22px 24px">
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 18 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                  <div style={{ width: 42, height: 42, borderRadius: 12, background: "var(--accent-bg)", border: "1px solid var(--border)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 20 }}>{CHANNEL_ICONS[ch.kind] ?? "📡"}</div>
                  <div>
                    <div style={{ fontSize: 14, fontWeight: 700, color: "var(--text-1)" }}>{ch.name}</div>
                    <StatusDot st={ch.is_active ? "healthy" : "error"} />
                  </div>
                </div>
                <div style={{ textAlign: "right" }}><div style={{ fontSize: 11, color: "var(--text-3)" }}>{ch.kind}</div></div>
              </div>
              <div style={{ display: "flex", justifyContent: "flex-end", marginTop: 12 }}>
                <button onClick={() => openConfig(ch.name, ch.is_active)} style={{ fontSize: 10, padding: "4px 12px", borderRadius: 6, background: "var(--accent-bg)", border: "1px solid var(--border)", color: "var(--accent)", cursor: "pointer", fontFamily: "inherit" }}>Configurar →</button>
              </div>
            </Card>
          ))}
        </div>
      )}

      {!loading && !hasReal && (
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16, marginBottom: 20 }}>
          {DEMO_CHANNELS.map((ch, i) => (
            <Card key={ch.id} delay={i * 80} pad="22px 24px">
              <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 18 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                  <div style={{ width: 42, height: 42, borderRadius: 12, background: `${ch.color}18`, border: `1px solid ${ch.color}30`, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 20 }}>{DEMO_ICONS[ch.id] ?? "📡"}</div>
                  <div><div style={{ fontSize: 14, fontWeight: 700, color: "var(--text-1)" }}>{ch.name}</div><StatusDot st={ch.status} /></div>
                </div>
                <div style={{ textAlign: "right" }}>
                  <div style={{ fontSize: 22, fontWeight: 700, color: ch.color }}>{ch.pct}%</div>
                  <div style={{ fontSize: 9, color: "var(--text-4)" }}>del total</div>
                </div>
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 12, marginBottom: 16 }}>
                {[{ label: "Sesiones", value: ch.sessions }, { label: "Msg. entradas", value: ch.msgs_in.toLocaleString() }, { label: "Msg. salidas", value: ch.msgs_out.toLocaleString() }].map(m => (
                  <div key={m.label} style={{ textAlign: "center", padding: "10px 8px", background: "var(--surface-alt)", borderRadius: 8, border: "1px solid var(--border-subtle)" }}>
                    <div style={{ fontSize: 16, fontWeight: 700, color: "var(--text-1)" }}>{m.value}</div>
                    <div style={{ fontSize: 9, color: "var(--text-4)", marginTop: 2 }}>{m.label}</div>
                  </div>
                ))}
              </div>
              <div style={{ marginBottom: 8 }}>
                <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 5 }}>
                  <span style={{ fontSize: 10, color: "var(--text-2)" }}>T. respuesta prom.</span>
                  <span style={{ fontSize: 11, fontWeight: 600, color: "var(--text-1)" }}>{ch.avg_resp}</span>
                </div>
                <Bar value={ch.bar} color={ch.color} delay={i * 80} />
              </div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: 12 }}>
                <span style={{ fontSize: 10, color: ch.delta >= 0 ? "#10B981" : "#EF4444", fontWeight: 600 }}>{ch.delta >= 0 ? "▲" : "▼"} {Math.abs(ch.delta)}% vs ayer</span>
                <button onClick={() => openConfig(ch.name, ch.status === "healthy")} style={{ fontSize: 10, padding: "4px 12px", borderRadius: 6, background: "var(--accent-bg)", border: "1px solid var(--border)", color: "var(--accent)", cursor: "pointer", fontFamily: "inherit" }}>Configurar →</button>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
