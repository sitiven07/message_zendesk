"use client";

import { useState, type CSSProperties } from "react";
import { login } from "../lib/api";

export function LoginModal({ onLogin }: { onLogin: () => void }) {
  const [user, setUser] = useState("");
  const [pass, setPass] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    try {
      await login(user, pass);
      onLogin();
    } catch (ex) {
      setErr((ex as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const inp: CSSProperties = {
    border: "1px solid rgba(42,54,79,.9)",
    borderRadius: 10,
    padding: "11px 14px",
    background: "rgba(11,17,32,.55)",
    color: "#f1f5f9",
    fontSize: 13,
    outline: "none",
    width: "100%",
    fontFamily: "inherit",
  };

  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 9999,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        background: "rgba(0,0,0,0.78)",
        backdropFilter: "blur(12px)",
      }}
    >
      <form
        onSubmit={submit}
        style={{
          width: 400,
          display: "flex",
          flexDirection: "column",
          gap: 20,
          background: "rgba(21,30,50,.96)",
          backdropFilter: "blur(24px)",
          border: "1px solid rgba(42,54,79,.9)",
          borderTop: "1px solid rgba(34,211,238,.22)",
          borderRadius: 20,
          padding: "40px 36px",
          boxShadow: "0 24px 64px rgba(0,0,0,.7)",
          animation: "fadeInUp 0.35s ease",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
          <div
            style={{
              width: 46,
              height: 46,
              borderRadius: 13,
              background: "rgba(34,211,238,0.08)",
              border: "1px solid rgba(34,211,238,0.3)",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              boxShadow: "0 0 22px rgba(34,211,238,.3)",
            }}
          >
            <svg width="28" height="28" viewBox="0 0 48 48" fill="none">
              <defs>
                <linearGradient id="mlg" x1="0" y1="0" x2="1" y2="1">
                  <stop offset="0%" stopColor="#22D3EE" />
                  <stop offset="100%" stopColor="#6366F1" />
                </linearGradient>
              </defs>
              <path d="M5 24 Q11 13 17 24 Q23 35 29 24 Q35 13 43 24" stroke="url(#mlg)" strokeWidth="3.5" strokeLinecap="round" fill="none" />
              <circle cx="24" cy="24" r="3.5" fill="#22D3EE" />
            </svg>
          </div>
          <div>
            <div style={{ fontSize: 17, fontWeight: 800, letterSpacing: "-.3px", color: "#f1f5f9" }}>
              ihungo <span style={{ color: "#22d3ee" }}>channel</span>
            </div>
            <div style={{ fontSize: 11, color: "#64748B" }}>Acceso al panel de control</div>
          </div>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: 7 }}>
          <span style={{ fontSize: 10, fontWeight: 700, letterSpacing: ".08em", textTransform: "uppercase", color: "#64748B" }}>USUARIO</span>
          <input value={user} onChange={e => setUser(e.target.value)} placeholder="nombre.agente" required autoFocus autoComplete="username" style={inp} />
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: 7 }}>
          <span style={{ fontSize: 10, fontWeight: 700, letterSpacing: ".08em", textTransform: "uppercase", color: "#64748B" }}>CONTRASEÑA</span>
          <input type="password" value={pass} onChange={e => setPass(e.target.value)} placeholder="••••••••" required autoComplete="current-password" style={inp} />
        </div>

        {err && (
          <div style={{ background: "rgba(239,68,68,.1)", border: "1px solid rgba(239,68,68,.3)", borderRadius: 8, padding: "10px 14px", fontSize: 12, color: "#fca5a5" }}>
            {err}
          </div>
        )}

        <button
          disabled={busy}
          style={{
            width: "100%",
            padding: "13px 0",
            fontSize: 14,
            fontWeight: 700,
            borderRadius: 10,
            border: "none",
            background: busy ? "rgba(34,211,238,.5)" : "#22d3ee",
            color: "#0b1120",
            cursor: busy ? "not-allowed" : "pointer",
            boxShadow: "0 4px 20px rgba(34,211,238,.3)",
            fontFamily: "inherit",
          }}
        >
          {busy ? "Autenticando…" : "Ingresar al sistema"}
        </button>
      </form>
    </div>
  );
}
