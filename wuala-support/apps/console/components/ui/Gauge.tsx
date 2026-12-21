export function Gauge({ value, color }: { value: number; color: string }) {
  const r = 26;
  const C = 2 * Math.PI * r;
  return (
    <svg width="68" height="68" viewBox="0 0 68 68" aria-hidden="true">
      <circle cx="34" cy="34" r={r} fill="none" stroke="var(--surface-alt2)" strokeWidth="6" />
      <circle
        cx="34"
        cy="34"
        r={r}
        fill="none"
        stroke={color}
        strokeWidth="6"
        strokeDasharray={`${(value / 100) * C} ${C}`}
        strokeDashoffset={C / 4}
        strokeLinecap="round"
        style={{
          transition: "stroke-dasharray 1.2s cubic-bezier(0.4,0,0.2,1) 0.3s",
          filter: `drop-shadow(0 0 6px ${color})`,
        }}
      />
      <text
        x="34"
        y="34"
        dominantBaseline="central"
        textAnchor="middle"
        fontSize="12"
        fontWeight="700"
        fill="var(--text-1)"
      >
        {value}%
      </text>
    </svg>
  );
}
