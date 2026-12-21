"use client";

import { useEffect, useState } from "react";

export function useCounter(target: number, dur = 1100, delay = 0): number {
  const [v, setV] = useState(0);
  useEffect(() => {
    const id = setTimeout(() => {
      const t0 = performance.now();
      const raf = (ts: number) => {
        const p = Math.min((ts - t0) / dur, 1);
        setV(Math.round((1 - Math.pow(1 - p, 3)) * target));
        if (p < 1) requestAnimationFrame(raf);
      };
      requestAnimationFrame(raf);
    }, delay);
    return () => clearTimeout(id);
  }, [target, dur, delay]);
  return v;
}
