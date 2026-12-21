"use client";

import { useState, type CSSProperties } from "react";
import { BACKEND_BASE } from "../../constants/env";
import { IC } from "../../constants/icons";
import { Card } from "../ui/Card";
import { SH, PageTitle } from "../ui/Card";
import { FormToggle } from "../forms/FormToggle";

export function WidgetView() {
  const [color, setColor] = useState("#22D3EE");
  const [greeting, setGreeting] = useState("¡Hola! ¿En qué te podemos ayudar hoy?");
  const [chatTitle, setChatTitle] = useState("Soporte Ihungo");
  const [position, setPosition] = useState<"bottom-right" | "bottom-left">("bottom-right");
  const [botEnable, setBotEnable] = useState(true);
  const [copied, setCopied] = useState(false);

  const embedScript = `<!-- Ihungo Channel Widget -->
<script>
  window.IhungoConfig = {
    apiUrl: "${BACKEND_BASE}",
    color: "${color}",
    greeting: "${greeting}",
    title: "${chatTitle}",
    position: "${position}",
    bot: ${botEnable}
  };
</script>
<script src="${BACKEND_BASE}/widget/embed.js" async></script>`;

  const iframeCode = `<iframe
  src="${BACKEND_BASE}/widget/?color=${encodeURIComponent(color)}&greeting=${encodeURIComponent(greeting)}&pos=${position}"
  style="position:fixed;${position === "bottom-right" ? "right:20px" : "left:20px"};bottom:20px;width:380px;height:600px;border:none;border-radius:16px;box-shadow:0 8px 32px rgba(0,0,0,0.3);z-index:9999"
  allow="microphone"
></iframe>`;

  function copyCode(code: string) {
    navigator.clipboard?.writeText(code).catch(() => { });
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  const inp12: CSSProperties = { width: "100%", padding: "8px 12px", borderRadius: 8, border: "1px solid var(--border)", background: "var(--surface-alt)", color: "var(--text-1)", fontSize: 12, fontFamily: "inherit", outline: "none" };

  return (
    <div style={{ padding: "20px 24px 32px" }}>
      <PageTitle title="Widget & Iframe" sub="Genera y personaliza el chat widget para incrustar en tu sitio web" />
      <div style={{ display: "grid", gridTemplateColumns: "340px 1fr", gap: 20 }}>
        {/* CONFIG */}
        <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <Card pad="20px 22px" delay={0}>
            <SH title="Personalización" />
            <div style={{ marginBottom: 14 }}>
              <div style={{ fontSize: 10, fontWeight: 700, color: "var(--text-4)", textTransform: "uppercase", letterSpacing: .8, marginBottom: 6 }}>TÍTULO DEL CHAT</div>
              <input value={chatTitle} onChange={e => setChatTitle(e.target.value)} style={inp12} placeholder="Soporte Ihungo" />
            </div>
            <div style={{ marginBottom: 14 }}>
              <div style={{ fontSize: 10, fontWeight: 700, color: "var(--text-4)", textTransform: "uppercase", letterSpacing: .8, marginBottom: 6 }}>MENSAJE DE BIENVENIDA</div>
              <textarea value={greeting} onChange={e => setGreeting(e.target.value)} rows={2} style={{ ...inp12, resize: "none" }} placeholder="¡Hola! ¿En qué te ayudamos?" />
            </div>
            <div style={{ marginBottom: 14 }}>
              <div style={{ fontSize: 10, fontWeight: 700, color: "var(--text-4)", textTransform: "uppercase", letterSpacing: .8, marginBottom: 8 }}>COLOR PRINCIPAL</div>
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <input type="color" value={color} onChange={e => setColor(e.target.value)} style={{ width: 40, height: 36, borderRadius: 8, border: "1px solid var(--border)", cursor: "pointer", background: "none", padding: 2 }} />
                <input value={color} onChange={e => setColor(e.target.value)} style={{ ...inp12, flex: 1 }} placeholder="#22D3EE" />
              </div>
            </div>
            <div style={{ marginBottom: 14 }}>
              <div style={{ fontSize: 10, fontWeight: 700, color: "var(--text-4)", textTransform: "uppercase", letterSpacing: .8, marginBottom: 8 }}>POSICIÓN</div>
              <div style={{ display: "flex", gap: 8 }}>
                {(["bottom-right", "bottom-left"] as const).map(p => (
                  <button key={p} onClick={() => setPosition(p)} style={{ flex: 1, padding: "8px 0", borderRadius: 7, border: `1px solid ${position === p ? "var(--accent)" : "var(--border)"}`, background: position === p ? "var(--accent-bg)" : "none", color: position === p ? "var(--accent)" : "var(--text-3)", fontSize: 10, cursor: "pointer", fontFamily: "inherit", fontWeight: position === p ? 600 : 400 }}>
                    {p === "bottom-right" ? "↘ Derecha" : "↙ Izquierda"}
                  </button>
                ))}
              </div>
            </div>
            <FormToggle label="Bot IA activado" desc="Responde automáticamente antes del agente" value={botEnable} onChange={setBotEnable} />
          </Card>
        </div>

        {/* PREVIEW + CODE */}
        <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <Card pad="20px 22px" delay={80}>
            <SH title="Vista previa del widget" />
            <div style={{ position: "relative", height: 220, background: "var(--surface-alt)", borderRadius: 10, border: "1px solid var(--border-subtle)", overflow: "hidden", display: "flex", alignItems: "flex-end", justifyContent: position === "bottom-right" ? "flex-end" : "flex-start", padding: 16 }}>
              <div style={{ background: "var(--surface-nav)", border: "1px solid var(--border)", borderRadius: 16, width: 220, boxShadow: "0 8px 32px rgba(0,0,0,0.3)" }}>
                <div style={{ background: color, borderRadius: "16px 16px 0 0", padding: "12px 16px", display: "flex", alignItems: "center", gap: 10 }}>
                  <div style={{ width: 28, height: 28, borderRadius: "50%", background: "rgba(255,255,255,0.2)", display: "flex", alignItems: "center", justifyContent: "center", fontSize: 14 }}>💬</div>
                  <div style={{ flex: 1 }}>
                    <div style={{ fontSize: 12, fontWeight: 700, color: "#fff" }}>{chatTitle || "Soporte"}</div>
                    <div style={{ fontSize: 9, color: "rgba(255,255,255,0.8)" }}>En línea</div>
                  </div>
                </div>
                <div style={{ padding: "10px 12px" }}>
                  <div style={{ background: color + "22", borderRadius: "12px 12px 12px 4px", padding: "8px 10px", fontSize: 10, color: "var(--text-1)", marginBottom: 8 }}>{greeting.slice(0, 60)}{greeting.length > 60 ? "…" : ""}</div>
                  <div style={{ display: "flex", gap: 6, marginTop: 8 }}>
                    <input readOnly placeholder="Escribe aquí…" style={{ flex: 1, padding: "6px 10px", borderRadius: 8, border: "1px solid var(--border)", background: "var(--surface-alt)", fontSize: 10, color: "var(--text-3)" }} />
                    <div style={{ width: 28, height: 28, borderRadius: 8, background: color, display: "flex", alignItems: "center", justifyContent: "center" }}>{IC.send}</div>
                  </div>
                </div>
              </div>
            </div>
          </Card>

          <Card pad="20px 22px" delay={160}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
              <SH title="Código de integración (Script)" />
              <button onClick={() => copyCode(embedScript)} style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 10, padding: "4px 10px", borderRadius: 6, background: copied ? "var(--accent-bg)" : "var(--surface-alt)", border: "1px solid var(--border)", color: copied ? "var(--accent)" : "var(--text-3)", cursor: "pointer", fontFamily: "inherit" }}>{IC.copy}{copied ? "Copiado ✓" : "Copiar"}</button>
            </div>
            <pre style={{ fontSize: 10, color: "var(--text-2)", background: "var(--surface-alt)", borderRadius: 8, padding: "12px 14px", overflowX: "auto", border: "1px solid var(--border-subtle)", lineHeight: 1.6, whiteSpace: "pre-wrap", wordBreak: "break-all" }}>{embedScript}</pre>
            <div style={{ fontSize: 10, color: "var(--text-4)", marginTop: 8 }}>Pega este código antes del cierre de {`</body>`} en tu sitio web.</div>
          </Card>

          <Card pad="20px 22px" delay={240}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 14 }}>
              <SH title="Código iframe alternativo" />
              <button onClick={() => copyCode(iframeCode)} style={{ display: "flex", alignItems: "center", gap: 5, fontSize: 10, padding: "4px 10px", borderRadius: 6, background: "var(--surface-alt)", border: "1px solid var(--border)", color: "var(--text-3)", cursor: "pointer", fontFamily: "inherit" }}>{IC.copy}Copiar iframe</button>
            </div>
            <pre style={{ fontSize: 10, color: "var(--text-2)", background: "var(--surface-alt)", borderRadius: 8, padding: "12px 14px", overflowX: "auto", border: "1px solid var(--border-subtle)", lineHeight: 1.6, whiteSpace: "pre-wrap", wordBreak: "break-all" }}>{iframeCode}</pre>
            <div style={{ fontSize: 10, color: "var(--text-4)", marginTop: 8 }}>Usa este iframe si no puedes agregar scripts externos.</div>
          </Card>
        </div>
      </div>
    </div>
  );
}
