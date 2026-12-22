import { IC } from "../../constants/icons";
import { NAV_LABELS } from "../../constants/navigation";
import { IhungoLogo } from "../ui/IhungoLogo";

const NAV_ICONS = [
  IC.grid, IC.wave, IC.user, IC.msg, IC.ticket,
  IC.bot, IC.agent, IC.chart, IC.link, IC.embed, IC.cog,
];

export function DashboardSidebar({
  sel,
  setSel,
  visibleIndices,
}: {
  sel: number;
  setSel: (n: number) => void;
  visibleIndices?: readonly number[];
}) {
  const items = NAV_LABELS.map((label, i) => ({ label, i }))
    .filter(({ i }) => !visibleIndices || visibleIndices.includes(i));

  return (
    <nav
      style={{
        width: 240,
        flexShrink: 0,
        background: "var(--surface-nav)",
        borderRight: "1px solid var(--border)",
        display: "flex",
        flexDirection: "column",
        paddingTop: 24,
        gap: 2,
        overflowY: "auto",
      }}
    >
      {items.map(({ label, i }) => (
        <button
          key={i}
          onClick={() => setSel(i)}
          style={{
            display: "flex",
            alignItems: "center",
            gap: 14,
            padding: "13px 22px",
            border: "none",
            cursor: "pointer",
            background: sel === i ? "var(--accent-bg)" : "transparent",
            borderLeft: sel === i ? "3px solid var(--accent)" : "3px solid transparent",
            color: sel === i ? "var(--accent)" : "var(--text-3)",
            fontSize: 14,
            fontWeight: sel === i ? 600 : 400,
            fontFamily: "inherit",
            textAlign: "left",
            transition: "all 0.18s ease",
          }}
        >
          <span
            style={{
              opacity: sel === i ? 1 : 0.6,
              flexShrink: 0,
              display: "flex",
              transform: "scale(1.3)",
              transformOrigin: "center",
            }}
          >
            {NAV_ICONS[i]}
          </span>
          {label}
        </button>
      ))}


      <div
        style={{
          marginTop: "auto",
          padding: "16px 18px",
          borderTop: "1px solid var(--border-subtle)",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 10 }}>
          <IhungoLogo size={20} />
          <div>
            <div style={{ fontSize: 13, fontWeight: 700, color: "var(--text-2)" }}>
              Ihungo Channel
            </div>
            <div style={{ fontSize: 11, color: "var(--text-4)" }}>v0.1 · Panel de control</div>
          </div>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 5, marginBottom: 10 }}>
          <div
            style={{
              width: 6,
              height: 6,
              borderRadius: "50%",
              background: "#10B981",
              animation: "pulse 2s infinite",
              flexShrink: 0,
            }}
          />
          <span style={{ fontSize: 11, color: "#10B981", fontWeight: 600 }}>Sistema operativo</span>
        </div>
        <button
          onClick={() => setSel(10)}
          style={{
            width: "100%",
            display: "flex",
            alignItems: "center",
            gap: 7,
            padding: "9px 12px",
            borderRadius: 9,
            border: "1px solid var(--border)",
            background: "var(--surface-alt)",
            color: "var(--text-3)",
            fontSize: 12,
            cursor: "pointer",
            fontFamily: "inherit",
            transition: "all 0.15s",
          }}
        >
          <span>⚙️</span> Configuración del workspace
        </button>
      </div>
    </nav>
  );
}
