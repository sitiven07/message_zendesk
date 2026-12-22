"use client";

import { useEffect, useState } from "react";
import { getTokens, api } from "../../lib/api";
import { NAV_LABELS, ROLE_NAV } from "../../constants/navigation";
import { IC } from "../../constants/icons";
import { IhungoLogo } from "../../components/ui/IhungoLogo";
import { Clock } from "../../components/layout/Clock";
import { DashboardSidebar } from "../../components/layout/DashboardSidebar";
import { LoginModal } from "../../components/LoginModal";
import { PanelView } from "../../components/views/PanelView";
import { ChannelsView } from "../../components/views/ChannelsView";
import { ClientsView } from "../../components/views/ClientsView";
import { ConversationsView } from "../../components/views/ConversationsView";
import { TicketsView } from "../../components/views/TicketsView";
import { BotView } from "../../components/views/BotView";
import { AgentsView } from "../../components/views/AgentsView";
import { ReportsView } from "../../components/views/ReportsView";
import { IntegrationsView } from "../../components/views/IntegrationsView";
import { WidgetView } from "../../components/views/WidgetView";
import { SettingsView } from "../../components/views/SettingsView";

type Theme = "dark" | "light";

function ViewRouter({ sel, setSel }: { sel: number; setSel: (n: number) => void }) {
  switch (sel) {
    case 0:  return <PanelView />;
    case 1:  return <ChannelsView />;
    case 2:  return <ClientsView />;
    case 3:  return <ConversationsView />;
    case 4:  return <TicketsView />;
    case 5:  return <BotView />;
    case 6:  return <AgentsView />;
    case 7:  return <ReportsView />;
    case 8:  return <IntegrationsView />;
    case 9:  return <WidgetView />;
    case 10: return <SettingsView setSel={setSel} />;
    default: return <PanelView />;
  }
}

export default function Dashboard() {
  const [mounted, setMounted]   = useState(false);
  const [sel, setSel]           = useState(0);
  const [theme, setTheme]       = useState<Theme>("light");
  const [authed, setAuthed]     = useState(false);
  const [userRole, setUserRole] = useState<"admin" | "operator">("admin");

  useEffect(() => {
    const saved = localStorage.getItem("ih-theme");
    if (saved === "light" || saved === "dark") setTheme(saved as Theme);
    setAuthed(!!getTokens());
    if (localStorage.getItem("ih-notif-sound") == null) localStorage.setItem("ih-notif-sound", "1");
    setMounted(true);
  }, []);

  // Fetch role after auth
  useEffect(() => {
    if (!authed) return;
    api<{ agent: { role: "admin" | "operator" } | null }>("/api/auth/me/")
      .then(d => {
        const role = d.agent?.role ?? "operator";
        setUserRole(role);
        // Si es operador y está en una sección no permitida, ir a Conversaciones
        if (role === "operator" && !ROLE_NAV.operator.includes(sel)) setSel(3);
      })
      .catch(() => {});
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [authed]);

  if (!mounted) return <div style={{ minHeight: "100vh", background: "#F3F7FB" }} />;

  function toggleTheme() {
    setTheme(t => {
      const next: Theme = t === "dark" ? "light" : "dark";
      localStorage.setItem("ih-theme", next);
      return next;
    });
  }

  return (
    <>
      {!authed && <LoginModal onLogin={() => setAuthed(true)} />}
      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:ital,wght@0,300;0,400;0,500;0,600;0,700;0,800;1,400&display=swap');
        *,*::before,*::after{box-sizing:border-box;margin:0;padding:0;}

        [data-theme="light"]{
          --bg:#F3F7FB;--surface:rgba(255,255,255,0.97);--surface-nav:rgba(255,255,255,0.99);
          --surface-alt:rgba(14,116,144,0.045);--surface-alt2:rgba(14,116,144,0.08);
          --surface-row:rgba(0,0,0,0.018);--border:rgba(14,116,144,0.14);
          --border-strong:rgba(14,116,144,0.30);--border-subtle:rgba(0,0,0,0.065);
          --text-1:#0F172A;--text-2:#1E3A5F;--text-3:#4A5568;--text-4:#94A3B8;
          --accent:#0E7490;--accent-warm:#F97316;
          --accent-bg:rgba(14,116,144,0.08);--accent-bg2:rgba(14,116,144,0.14);
          --shadow:0 2px 16px rgba(14,116,144,0.07),0 1px 4px rgba(0,0,0,0.04);
          --dot-color:rgba(14,116,144,0.08);--glow-color:rgba(14,116,144,0.06);
        }
        [data-theme="dark"]{
          --bg:#0A1628;--surface:rgba(16,24,42,0.80);--surface-nav:rgba(8,14,28,0.96);
          --surface-alt:rgba(255,255,255,0.03);--surface-alt2:rgba(255,255,255,0.055);
          --surface-row:rgba(255,255,255,0.025);--border:rgba(20,184,166,0.12);
          --border-strong:rgba(20,184,166,0.26);--border-subtle:rgba(255,255,255,0.055);
          --text-1:#F0F4F8;--text-2:#94A3B8;--text-3:#64748B;--text-4:#475569;
          --accent:#14B8A6;--accent-warm:#F97316;
          --accent-bg:rgba(20,184,166,0.10);--accent-bg2:rgba(20,184,166,0.18);
          --shadow:0 4px 24px rgba(0,0,0,0.32);
          --dot-color:rgba(20,184,166,0.055);--glow-color:rgba(20,184,166,0.05);
        }

        body{background:var(--bg,#F3F7FB);font-family:'Plus Jakarta Sans',system-ui,sans-serif;overflow-x:hidden;transition:background 0.35s ease;-webkit-font-smoothing:antialiased;}
        @keyframes fadeInUp{from{opacity:0;transform:translateY(14px);}to{opacity:1;transform:translateY(0);}}
        @keyframes pulse{0%,100%{opacity:1;transform:scale(1);}50%{opacity:0.5;transform:scale(1.4);}}
        @keyframes glowPulse{0%,100%{opacity:0.3;}50%{opacity:0.8;}}
        @keyframes spin{from{transform:rotate(0deg);}to{transform:rotate(360deg);}}
        @keyframes slideInRight{from{transform:translateX(100%);opacity:0;}to{transform:translateX(0);opacity:1;}}
        ::-webkit-scrollbar{width:4px;height:4px;}
        ::-webkit-scrollbar-track{background:transparent;}
        ::-webkit-scrollbar-thumb{background:var(--border-strong);border-radius:2px;}
        a,button,input,textarea{font-family:'Plus Jakarta Sans',system-ui,sans-serif;}
        input,textarea{outline:none;}
      `}</style>

      <div data-theme={theme} style={{ height: "100vh", display: "flex", flexDirection: "column", background: "var(--bg)", color: "var(--text-1)", overflow: "hidden", position: "relative", transition: "background 0.3s ease,color 0.3s ease" }}>
        {/* Background decorations */}
        <div style={{ position: "fixed", inset: 0, pointerEvents: "none", zIndex: 0, backgroundImage: "radial-gradient(circle,var(--dot-color) 1px,transparent 1px)", backgroundSize: "32px 32px" }} />
        <div style={{ position: "fixed", top: -300, left: -200, width: 700, height: 700, borderRadius: "50%", background: "radial-gradient(circle,var(--glow-color) 0%,transparent 65%)", pointerEvents: "none", zIndex: 0, animation: "glowPulse 7s ease-in-out infinite" }} />

        <div style={{ position: "relative", zIndex: 1, display: "flex", flexDirection: "column", height: "100%" }}>
          {/* HEADER */}
          <header style={{ display: "flex", alignItems: "center", justifyContent: "space-between", padding: "0 28px", height: 56, flexShrink: 0, borderBottom: "1px solid var(--border)", background: "var(--surface-nav)", backdropFilter: "blur(20px)", transition: "background 0.3s ease,border-color 0.3s ease" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
              <IhungoLogo size={30} />
              <div>
                <div style={{ fontSize: 15, fontWeight: 700, color: "var(--text-1)", letterSpacing: -0.3 }}>ihungo <span style={{ color: "var(--accent)" }}>channel</span></div>
                <div style={{ fontSize: 11, color: "var(--text-4)", letterSpacing: 1, textTransform: "uppercase" }}>Plataforma de soporte omnicanal</div>
              </div>
            </div>

            <div style={{ textAlign: "center" }}>
              <div style={{ fontSize: 14, fontWeight: 700, color: "var(--text-1)", letterSpacing: 0.4 }}>CENTRAL IHUNGO · {NAV_LABELS[sel]?.toUpperCase()}</div>
              <div style={{ fontSize: 12, color: "var(--text-4)" }}>Ecosistema de soporte y experiencia unificada</div>
            </div>

            <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 7, padding: "5px 14px", borderRadius: 24, background: "rgba(16,185,129,0.1)", border: "1px solid rgba(16,185,129,0.28)" }}>
                <div style={{ width: 7, height: 7, borderRadius: "50%", background: "#10B981", boxShadow: "0 0 8px #10B981", animation: "pulse 2s infinite" }} />
                <span style={{ fontSize: 12, fontWeight: 700, color: "#10B981", letterSpacing: 0.4 }}>SISTEMA EN VIVO</span>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13, color: "var(--text-3)" }}>
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="12" cy="12" r="10" /><polyline points="12 6 12 12 16 14" /></svg>
                <Clock />
              </div>
              <button onClick={toggleTheme} style={{ display: "flex", alignItems: "center", gap: 7, padding: "6px 14px", borderRadius: 24, background: "var(--surface-alt2)", border: "1px solid var(--border)", color: "var(--text-2)", cursor: "pointer", fontSize: 13, fontWeight: 500, transition: "all 0.2s ease" }}>
                {theme === "dark" ? IC.sun : IC.moon}
                {theme === "dark" ? "Claro" : "Oscuro"}
              </button>
            </div>
          </header>

          {/* BODY */}
          <div style={{ display: "flex", flex: 1, overflow: "hidden" }}>
            <DashboardSidebar sel={sel} setSel={setSel} visibleIndices={ROLE_NAV[userRole]} />
            <main style={{ flex: 1, overflowY: sel === 3 ? "hidden" : "auto", display: "flex", flexDirection: "column" }}>
              <ViewRouter sel={sel} setSel={setSel} />
            </main>
          </div>
        </div>
      </div>
    </>
  );
}
