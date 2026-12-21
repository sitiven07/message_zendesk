export function IhungoLogo({ size = 32 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" fill="none" aria-label="Ihungo Channel">
      <defs>
        <linearGradient id="lg1" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="var(--accent)" />
          <stop offset="100%" stopColor="#6366F1" />
        </linearGradient>
        <filter id="gw">
          <feGaussianBlur stdDeviation="1.8" result="b" />
          <feMerge>
            <feMergeNode in="b" />
            <feMergeNode in="SourceGraphic" />
          </feMerge>
        </filter>
      </defs>
      <path d="M5 24 Q11 13 17 24 Q23 35 29 24 Q35 13 43 24" stroke="url(#lg1)" strokeWidth="3" strokeLinecap="round" fill="none" filter="url(#gw)" />
      <path d="M5 32 Q11 21 17 32 Q23 43 29 32 Q35 21 43 32" stroke="url(#lg1)" strokeWidth="1.8" strokeLinecap="round" fill="none" opacity="0.4" />
      <circle cx="24" cy="24" r="3.2" fill="var(--accent)" filter="url(#gw)" />
    </svg>
  );
}
