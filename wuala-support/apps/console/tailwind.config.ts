import type { Config } from "tailwindcss";

export default {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#0B1120",
        surface: "#151E32",
        "surface-2": "#1a2540",
        rim: "#2A364F",
        brand: {
          DEFAULT: "#22D3EE",
          dim: "rgba(34,211,238,0.12)",
          glow: "rgba(34,211,238,0.25)",
        },
        amber: { DEFAULT: "#F59E0B", dim: "rgba(245,158,11,0.12)" },
        emerald: { DEFAULT: "#10B981", dim: "rgba(16,185,129,0.12)" },
        sky: { DEFAULT: "#3B82F6", dim: "rgba(59,130,246,0.12)" },
        violet: { DEFAULT: "#8B5CF6", dim: "rgba(139,92,246,0.12)" },
        coral: { DEFAULT: "#EF4444", dim: "rgba(239,68,68,0.12)" },
        ink: {
          1: "#F8FAFC",
          2: "#94A3B8",
          3: "#64748B",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "Segoe UI", "sans-serif"],
        mono: ["JetBrains Mono", "Fira Code", "monospace"],
      },
      borderRadius: {
        xl: "12px",
        "2xl": "16px",
        "3xl": "20px",
      },
      boxShadow: {
        "glow-brand": "0 0 20px rgba(34,211,238,0.2), 0 0 40px rgba(34,211,238,0.08)",
        "glow-sm": "0 0 8px rgba(34,211,238,0.3)",
        card: "0 4px 24px rgba(0,0,0,0.4), inset 0 1px 0 rgba(255,255,255,0.04)",
        "card-hover": "0 8px 32px rgba(0,0,0,0.5), inset 0 1px 0 rgba(255,255,255,0.06)",
      },
      backgroundImage: {
        "dot-grid": "radial-gradient(circle, rgba(42,54,79,0.5) 1px, transparent 1px)",
        "glow-top": "radial-gradient(ellipse 70% 50% at 50% -10%, rgba(34,211,238,0.09) 0%, transparent 70%)",
        "glow-brand": "radial-gradient(circle at center, rgba(34,211,238,0.15), transparent 70%)",
        "gradient-surface":
          "linear-gradient(135deg, rgba(21,30,50,0.95) 0%, rgba(11,17,32,0.98) 100%)",
      },
      backgroundSize: {
        "dot-28": "28px 28px",
      },
      animation: {
        "pulse-slow": "pulse 3s cubic-bezier(0.4,0,0.6,1) infinite",
        "spin-slow": "spin 8s linear infinite",
        "fade-in": "fadeIn 0.2s ease",
        "slide-up": "slideUp 0.25s ease",
      },
      keyframes: {
        fadeIn: {
          from: { opacity: "0" },
          to: { opacity: "1" },
        },
        slideUp: {
          from: { opacity: "0", transform: "translateY(6px)" },
          to: { opacity: "1", transform: "translateY(0)" },
        },
      },
      transitionTimingFunction: {
        smooth: "cubic-bezier(0.4,0,0.2,1)",
      },
    },
  },
  plugins: [],
} satisfies Config;
