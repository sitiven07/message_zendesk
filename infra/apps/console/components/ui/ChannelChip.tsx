export function ChannelChip({ name, color }: { name: string; color: string }) {
  return (
    <div
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: 6,
        padding: "3px 10px",
        borderRadius: 6,
        background: `${color}18`,
        border: `1px solid ${color}30`,
      }}
    >
      <div
        style={{
          width: 6,
          height: 6,
          borderRadius: "50%",
          background: color,
          boxShadow: `0 0 5px ${color}`,
        }}
      />
      <span style={{ fontSize: 13, color: "var(--text-1)", fontWeight: 500 }}>{name}</span>
    </div>
  );
}
