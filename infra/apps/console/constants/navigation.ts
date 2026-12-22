import type { ReactNode } from "react";

export interface NavItem {
  label: string;
  icon: ReactNode;
}

// Icons are assigned at runtime by DashboardSidebar to avoid importing IC here.
// NAV_LABELS is the source of truth; icons are injected via the IC constant.
export const NAV_LABELS = [
  "Panel General",
  "Canales Integrados",
  "Clientes (CDP)",
  "Conversaciones",
  "Tickets",
  "Bot & IA",
  "Agentes",
  "Reportes",
  "Integraciones",
  "Widget & Iframe",
  "Configuración",
] as const;

export type NavIndex = 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10;

/** Índices visibles para cada rol. */
export const ROLE_NAV: Record<"admin" | "operator", readonly number[]> = {
  admin: [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10],
  operator: [3, 4],
};
