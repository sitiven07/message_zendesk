export function since(iso?: string | null): string {
  if (!iso) return "";
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return `${Math.floor(s)}s`;
  if (s < 3600) return `${Math.floor(s / 60)} min`;
  if (s < 86400) return `${Math.floor(s / 3600)} h`;
  return `${Math.floor(s / 86400)} d`;
}

export function time(iso: string): string {
  return new Date(iso).toLocaleTimeString("es-CO", { hour: "2-digit", minute: "2-digit" });
}

export const STATUS_LABEL: Record<string, string> = {
  bot: "Bot",
  queued: "En cola",
  assigned: "Asignado",
  resolved: "Resuelto",
  closed: "Cerrado",
};

export const CHANNEL_LABEL: Record<string, string> = {
  web: "Web",
  whatsapp: "WhatsApp",
  messenger: "Messenger",
  facebook: "Facebook",
};

export function elapsed(ts: string | null): string {
  if (!ts) return "—";
  const s = Math.round((Date.now() - new Date(ts).getTime()) / 1000);
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m`;
  return `${Math.floor(m / 60)}h`;
}

const CHAN_LABEL_MAP: Record<string, string> = {
  whatsapp: "WhatsApp",
  web: "Web Widget",
  widget: "Web Widget",
  messenger: "Messenger",
  email: "Email",
};
export function chanLabel(ch?: string | null): string {
  return CHAN_LABEL_MAP[(ch || "").toLowerCase()] ?? ch ?? "—";
}

const CHAN_COLOR_MAP: Record<string, string> = {
  whatsapp: "#22D3EE",
  web: "#10B981",
  widget: "#10B981",
  messenger: "#F59E0B",
  email: "#8B5CF6",
};
export function chanColor(ch?: string | null): string {
  return CHAN_COLOR_MAP[(ch || "").toLowerCase()] ?? "#64748B";
}

export function convStatus(st: string): string {
  if (st === "open" || st === "assigned") return "abierta";
  if (st === "queued") return "en_cola";
  if (st === "resolved" || st === "closed") return "resuelta";
  return st;
}

export function initials(name: string): string {
  return name
    .split(" ")
    .slice(0, 2)
    .map(w => w[0] ?? "")
    .join("")
    .toUpperCase();
}
