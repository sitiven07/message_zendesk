const STATUS_CFG: Record<string, { bg: string; color: string; label: string }> = {
  abierta:  { bg: "rgba(249,115,22,0.12)",  color: "#F97316", label: "Abierta" },
  bot:      { bg: "rgba(167,139,250,0.12)", color: "#A78BFA", label: "Con bot" },
  en_cola:  { bg: "rgba(251,191,36,0.14)",  color: "#D97706", label: "En cola" },
  resuelta: { bg: "rgba(16,185,129,0.14)",  color: "#10B981", label: "Resuelta" },
};

export function StatusBadge({ status }: { status: string }) {
  const c = STATUS_CFG[status] ?? STATUS_CFG.abierta;
  return (
    <span
      style={{
        fontSize: 12,
        fontWeight: 600,
        padding: "3px 10px",
        borderRadius: 20,
        background: c.bg,
        color: c.color,
      }}
    >
      {c.label}
    </span>
  );
}
