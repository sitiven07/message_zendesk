export function StatusDot({ st }: { st: string }) {
  const c = st === "healthy" ? "#10B981" : st === "degraded" ? "#F59E0B" : "#EF4444";
  const l = st === "healthy" ? "Operativo" : st === "degraded" ? "Degradado" : "Caído";
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 5 }}>
      <div
        style={{
          width: 7,
          height: 7,
          borderRadius: "50%",
          background: c,
          boxShadow: `0 0 6px ${c}`,
          animation: st === "healthy" ? "pulse 2s infinite" : "none",
        }}
      />
      <span style={{ fontSize: 13, color: c }}>{l}</span>
    </div>
  );
}
