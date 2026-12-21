"use client";

import { useState, type CSSProperties } from "react";
import { playNotifSound, setNotifSoundEnabled, getNotifSoundEnabled } from "../../lib/audio";
import { PageTitle } from "../ui/Card";
import { StatusDot } from "../ui/StatusDot";
import { FormRow } from "../forms/FormRow";
import { FormToggle } from "../forms/FormToggle";

const TABS = [
  { label: "General",        icon: "⚙️" },
  { label: "Notificaciones", icon: "🔔" },
  { label: "Apariencia",     icon: "🎨" },
  { label: "Bot & IA",       icon: "🤖" },
  { label: "Canales",        icon: "📡" },
  { label: "Privacidad",     icon: "🔒" },
];

export function SettingsView({ setSel }: { setSel: (n: number) => void }) {
  const [tab, setTab] = useState(0);
  const [wsName, setWsName]           = useState("Ihungo Channel");
  const [tz, setTz]                   = useState("America/Bogota");
  const [autoAssign, setAutoAssign]   = useState(true);
  const [csat, setCsat]               = useState(true);
  const [maxSession, setMaxSession]   = useState("30");
  const [notifSound, setNotifSound]   = useState(getNotifSoundEnabled);
  const [notifBell, setNotifBell]     = useState(true);
  const [notifQueue, setNotifQueue]   = useState(true);
  const [notifEmail, setNotifEmail]   = useState(false);
  const [adminEmail, setAdminEmail]   = useState("");
  const [compactMode, setCompactMode] = useState(false);
  const [animations, setAnimations]   = useState(true);
  const [botOn, setBotOn]             = useState(true);
  const [botThr, setBotThr]           = useState("85");
  const [botTurns, setBotTurns]       = useState("5");
  const [botEsc, setBotEsc]           = useState(true);
  const [retention, setRetention]     = useState("90");
  const [gdpr, setGdpr]               = useState(false);
  const [audit, setAudit]             = useState(true);
  const [saved, setSaved]             = useState(false);

  function handleSave() {
    setNotifSoundEnabled(notifSound);
    setSaved(true);
    setTimeout(() => setSaved(false), 2200);
  }
  function testSound() {
    setNotifSound(true);
    setNotifSoundEnabled(true);
    playNotifSound();
  }

  const inp: CSSProperties = { width: "100%", padding: "9px 12px", borderRadius: 8, border: "1px solid var(--border)", background: "var(--surface-alt)", color: "var(--text-1)", fontSize: 12, fontFamily: "inherit", outline: "none" };
  const navBtn = (label: string, idx: number) => (
    <button onClick={() => setSel(idx)} style={{ display: "flex", alignItems: "center", gap: 7, fontSize: 11, padding: "7px 14px", borderRadius: 8, background: "var(--accent-bg)", border: "1px solid var(--border)", color: "var(--accent)", cursor: "pointer", fontFamily: "inherit", fontWeight: 600, marginTop: 10 }}>
      {label} →
    </button>
  );

  return (
    <div style={{ padding: "20px 24px 32px" }}>
      <PageTitle title="Configuración" sub="Parámetros del workspace · Ihungo Channel" />
      <div style={{ display: "grid", gridTemplateColumns: "190px 1fr", gap: 20 }}>
        <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          {TABS.map((t, i) => (
            <button key={i} onClick={() => setTab(i)} style={{ display: "flex", alignItems: "center", gap: 10, padding: "11px 14px", borderRadius: 12, border: `1px solid ${tab === i ? "var(--border-strong)" : "var(--border)"}`, background: tab === i ? "var(--accent-bg2)" : "transparent", color: tab === i ? "var(--accent)" : "var(--text-3)", fontSize: 12, fontWeight: tab === i ? 700 : 400, cursor: "pointer", fontFamily: "inherit", textAlign: "left", transition: "all 0.15s ease", boxShadow: tab === i ? "var(--shadow)" : "none" }}>
              <span style={{ fontSize: 16 }}>{t.icon}</span>{t.label}
            </button>
          ))}
        </div>

        <div style={{ background: "var(--surface)", border: "1px solid var(--border)", borderRadius: 14, padding: "24px 28px" }}>
          {tab === 0 && (
            <>
              <div style={{ fontSize: 15, fontWeight: 700, color: "var(--text-1)", marginBottom: 20 }}>General</div>
              <FormRow label="Nombre del workspace"><input value={wsName} onChange={e => setWsName(e.target.value)} style={inp} placeholder="Ihungo Channel" /></FormRow>
              <FormRow label="Zona horaria"><input value={tz} onChange={e => setTz(e.target.value)} style={inp} placeholder="America/Bogota" /></FormRow>
              <FormRow label="Idioma del sistema"><input value="Español (Colombia)" readOnly style={{ ...inp, opacity: 0.7 }} /></FormRow>
              <FormToggle label="Auto-asignación de conversaciones" desc="Asigna al agente disponible más idóneo" value={autoAssign} onChange={setAutoAssign} />
              <FormToggle label="CSAT automático al cerrar" desc="Encuesta de satisfacción tras resolver" value={csat} onChange={setCsat} />
              <FormRow label="Duración máxima de sesión (min)"><input type="number" value={maxSession} onChange={e => setMaxSession(e.target.value)} style={inp} /></FormRow>
              <div style={{ marginTop: 14, padding: "12px 16px", background: "var(--accent-bg)", borderRadius: 10, border: "1px solid var(--border)", fontSize: 11, color: "var(--text-2)" }}>💡 Accesos rápidos a otras secciones</div>
              {navBtn("Ir a Canales →", 1)}
              {navBtn("Ir a Agentes →", 5)}
            </>
          )}

          {tab === 1 && (
            <>
              <div style={{ fontSize: 15, fontWeight: 700, color: "var(--text-1)", marginBottom: 20 }}>Notificaciones</div>
              <FormToggle label="Sonido al recibir mensajes" desc="Reproduce un tono corto cuando llega un mensaje" value={notifSound} onChange={v => { setNotifSound(v); setNotifSoundEnabled(v); }} />
              <div style={{ paddingLeft: 0, marginBottom: 12 }}>
                <button onClick={testSound} style={{ fontSize: 10, padding: "5px 14px", borderRadius: 7, background: "var(--surface-alt2)", border: "1px solid var(--border)", color: "var(--text-2)", cursor: "pointer", fontFamily: "inherit" }}>🔊 Probar sonido</button>
              </div>
              <FormToggle label="Alertas de escritorio" desc="Notificaciones del navegador al recibir mensajes" value={notifBell} onChange={setNotifBell} />
              <FormToggle label="Alerta de cola alta" desc="Avisar cuando hay más de 10 conversaciones en espera" value={notifQueue} onChange={setNotifQueue} />
              <FormToggle label="Resúmenes por email" desc="Informe diario al administrador" value={notifEmail} onChange={setNotifEmail} />
              {notifEmail && <FormRow label="Email del administrador"><input type="email" value={adminEmail} onChange={e => setAdminEmail(e.target.value)} style={inp} placeholder="admin@empresa.com" /></FormRow>}
              {navBtn("Ir a Alertas →", 6)}
            </>
          )}

          {tab === 2 && (
            <>
              <div style={{ fontSize: 15, fontWeight: 700, color: "var(--text-1)", marginBottom: 20 }}>Apariencia</div>
              <div style={{ padding: "14px 16px", background: "var(--accent-bg)", border: "1px solid var(--border)", borderRadius: 10, fontSize: 11, color: "var(--text-2)", marginBottom: 18 }}>💡 El tema claro/oscuro se controla con el botón en el encabezado del panel.</div>
              <FormToggle label="Modo compacto" desc="Reduce el espacio entre elementos del panel" value={compactMode} onChange={setCompactMode} />
              <FormToggle label="Animaciones y transiciones" desc="Efectos visuales al navegar entre secciones" value={animations} onChange={setAnimations} />
              <FormRow label="Vista previa de estilo">
                <div style={{ display: "flex", gap: 8 }}>
                  {["#0E7490", "#7C3AED", "#059669", "#D97706", "#DC2626"].map(c => (
                    <div key={c} title={c} style={{ width: 28, height: 28, borderRadius: "50%", background: c, cursor: "pointer", border: "2px solid transparent", boxShadow: "0 2px 8px rgba(0,0,0,0.15)" }} />
                  ))}
                </div>
              </FormRow>
              {navBtn("Ir a Widget & Iframe →", 8)}
            </>
          )}

          {tab === 3 && (
            <>
              <div style={{ fontSize: 15, fontWeight: 700, color: "var(--text-1)", marginBottom: 20 }}>Bot & IA</div>
              <FormToggle label="Bot activado" desc="El bot responde automáticamente antes del agente" value={botOn} onChange={setBotOn} />
              <FormRow label="Umbral de contención (%)"><input type="number" value={botThr} onChange={e => setBotThr(e.target.value)} style={inp} placeholder="85" /></FormRow>
              <FormRow label="Turnos máximos del bot antes de escalar"><input type="number" value={botTurns} onChange={e => setBotTurns(e.target.value)} style={inp} placeholder="5" /></FormRow>
              <FormToggle label="Escalación automática al agente" desc="Si el bot no resuelve en N turnos, escala" value={botEsc} onChange={setBotEsc} />
              {navBtn("Ir a Bot & IA →", 4)}
            </>
          )}

          {tab === 4 && (
            <>
              <div style={{ fontSize: 15, fontWeight: 700, color: "var(--text-1)", marginBottom: 20 }}>Canales</div>
              <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                {[
                  { name: "WhatsApp Business", st: "healthy",  msgs: "1,842", icon: "💬" },
                  { name: "Web Widget",         st: "healthy",  msgs: "1,120", icon: "🌐" },
                  { name: "Meta Messenger",     st: "degraded", msgs: "694",   icon: "📱" },
                  { name: "Email / SMTP",       st: "healthy",  msgs: "312",   icon: "✉️" },
                ].map((c, i) => (
                  <div key={i} style={{ display: "flex", alignItems: "center", gap: 12, padding: "12px 14px", background: "var(--surface-alt)", borderRadius: 12, border: "1px solid var(--border-subtle)" }}>
                    <span style={{ fontSize: 20, flexShrink: 0 }}>{c.icon}</span>
                    <div style={{ flex: 1 }}>
                      <div style={{ fontSize: 12, fontWeight: 600, color: "var(--text-1)" }}>{c.name}</div>
                      <StatusDot st={c.st} />
                      <div style={{ fontSize: 10, color: "var(--text-4)", marginTop: 1 }}>{c.msgs} mensajes hoy</div>
                    </div>
                    <button onClick={() => setSel(1)} style={{ fontSize: 10, padding: "5px 12px", borderRadius: 8, background: "var(--accent-bg)", border: "1px solid var(--border)", color: "var(--accent)", cursor: "pointer", fontFamily: "inherit", fontWeight: 600 }}>Configurar →</button>
                  </div>
                ))}
              </div>
              {navBtn("Ver todos los canales →", 1)}
            </>
          )}

          {tab === 5 && (
            <>
              <div style={{ fontSize: 15, fontWeight: 700, color: "var(--text-1)", marginBottom: 20 }}>Privacidad & Datos</div>
              <FormRow label="Retención de conversaciones (días)"><input type="number" value={retention} onChange={e => setRetention(e.target.value)} style={inp} placeholder="90" /></FormRow>
              <FormToggle label="Anonimización GDPR" desc="Ocultar datos personales en exports y logs" value={gdpr} onChange={setGdpr} />
              <FormToggle label="Log de auditoría activo" desc="Registrar todas las acciones de agentes" value={audit} onChange={setAudit} />
              <div style={{ marginTop: 16, display: "flex", gap: 8 }}>
                <button style={{ fontSize: 11, padding: "8px 16px", borderRadius: 9, background: "var(--surface-alt)", border: "1px solid var(--border-subtle)", color: "var(--text-3)", cursor: "pointer", fontFamily: "inherit" }}>📥 Exportar datos</button>
                <button style={{ fontSize: 11, padding: "8px 16px", borderRadius: 9, background: "rgba(239,68,68,0.07)", border: "1px solid rgba(239,68,68,0.2)", color: "#EF4444", cursor: "pointer", fontFamily: "inherit" }}>🗑 Eliminar datos</button>
              </div>
            </>
          )}

          <div style={{ marginTop: 28, display: "flex", justifyContent: "flex-end", gap: 10 }}>
            {saved && <div style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12, color: "#10B981", animation: "fadeInUp 0.3s ease" }}><span>✓</span> Configuración guardada</div>}
            <button onClick={handleSave} style={{ padding: "10px 24px", borderRadius: 10, border: "none", background: "var(--accent)", color: "#fff", fontSize: 13, fontWeight: 700, cursor: "pointer", fontFamily: "inherit", boxShadow: "0 4px 14px rgba(14,116,144,0.3)", transition: "opacity 0.2s" }}>
              Guardar cambios
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
