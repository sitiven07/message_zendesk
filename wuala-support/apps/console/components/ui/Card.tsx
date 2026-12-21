import type { CSSProperties, ReactNode } from "react";

export function Card({
  children,
  style,
  delay = 0,
  pad = "20px 22px",
}: {
  children: ReactNode;
  style?: CSSProperties;
  delay?: number;
  pad?: string;
}) {
  return (
    <section
      style={{
        background: "var(--surface)",
        border: "1px solid var(--border)",
        borderRadius: 14,
        backdropFilter: "blur(16px)",
        animation: `fadeInUp 0.45s ease ${delay}ms both`,
        padding: pad,
        ...style,
      }}
    >
      {children}
    </section>
  );
}

export function SH({
  title,
  sub,
  right,
}: {
  title: string;
  sub?: string;
  right?: ReactNode;
}) {
  return (
    <div
      style={{
        display: "flex",
        justifyContent: "space-between",
        alignItems: "flex-start",
        marginBottom: sub ? 16 : 12,
      }}
    >
      <div>
        <div
          style={{
            fontSize: 13,
            fontWeight: 700,
            color: "var(--text-1)",
            letterSpacing: 0.5,
            textTransform: "uppercase",
          }}
        >
          {title}
        </div>
        {sub && (
          <div style={{ fontSize: 12, color: "var(--text-4)", marginTop: 3 }}>
            {sub}
          </div>
        )}
      </div>
      {right}
    </div>
  );
}

export function PageTitle({ title, sub }: { title: string; sub: string }) {
  return (
    <div style={{ marginBottom: 22, animation: "fadeInUp 0.4s ease 0.05s both" }}>
      <h1 style={{ fontSize: 26, fontWeight: 700, color: "var(--text-1)", letterSpacing: -0.5 }}>
        {title}
      </h1>
      <p style={{ fontSize: 14, color: "var(--text-4)", marginTop: 4 }}>{sub}</p>
    </div>
  );
}
