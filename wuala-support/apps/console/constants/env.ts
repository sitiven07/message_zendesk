export const BACKEND_BASE =
  process.env.NEXT_PUBLIC_BACKEND_API ?? "http://localhost:8000";

export const WS_BASE = BACKEND_BASE.replace(/^http/, "ws");
