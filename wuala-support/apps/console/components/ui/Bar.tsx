"use client";

import { useEffect, useState } from "react";

export function Bar({
  value,
  color,
  delay = 0,
}: {
  value: number;
  color: string;
  delay?: number;
}) {
  const [w, setW] = useState(0);
  useEffect(() => {
    const t = setTimeout(() => setW(value), delay + 300);
    return () => clearTimeout(t);
  }, [value, delay]);
  return (
    <div
      style={{
        height: 7,
        background: "var(--surface-alt2)",
        borderRadius: 5,
        overflow: "hidden",
      }}
    >
      <div
        style={{
          height: "100%",
          borderRadius: 5,
          background: `linear-gradient(90deg,${color}99,${color})`,
          width: `${w}%`,
          transition: `width 1s cubic-bezier(0.4,0,0.2,1) ${delay}ms`,
          boxShadow: `0 0 8px ${color}45`,
        }}
      />
    </div>
  );
}
