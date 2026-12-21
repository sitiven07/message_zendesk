/* Demo / static data used as fallback when the backend returns empty results.
   All values are illustrative and do NOT represent real customers or agents. */

function hdata(base: number, p1: number, p2: number, seed: number): number[] {
  return Array.from({ length: 25 }, (_, i) => {
    const a = Math.exp(-0.5 * Math.pow((i - p1) / 2.5, 2));
    const b = Math.exp(-0.5 * Math.pow((i - p2) / 2.5, 2));
    return Math.round(
      (base * (a * 0.9 + b * 0.7 + 0.15)) * (Math.sin(i * 7.3 + seed) * 0.08 + 1),
    );
  });
}

export const WA_H = hdata(48, 10, 20, 1.1);
export const WEB_H = hdata(38, 11, 16, 2.3);
export const MSG_H = hdata(24, 12, 19, 0.7);
export const EML_H = hdata(16, 9, 14, 3.2);

export const CHANNEL_SERIES = [
  { label: "WhatsApp", data: WA_H, color: "#F97316" },
  { label: "Web Widget", data: WEB_H, color: "#14B8A6" },
  { label: "Messenger", data: MSG_H, color: "#A78BFA" },
  { label: "Email", data: EML_H, color: "#FBBF24" },
] as const;

export interface DemoChannel {
  id: string;
  name: string;
  sessions: number;
  pct: number;
  delta: number;
  bar: number;
  color: string;
  msgs_in: number;
  msgs_out: number;
  avg_resp: string;
  status: string;
}

export const DEMO_CHANNELS: DemoChannel[] = [
  { id: "wa",  name: "WhatsApp",   sessions: 548, pct: 44, delta: +12.4, bar: 88, color: "#F97316", msgs_in: 1842, msgs_out: 1654, avg_resp: "1m 12s", status: "healthy" },
  { id: "web", name: "Web Widget", sessions: 349, pct: 28, delta: +8.7,  bar: 73, color: "#14B8A6", msgs_in: 1120, msgs_out: 980,  avg_resp: "2m 03s", status: "healthy" },
  { id: "msg", name: "Messenger",  sessions: 224, pct: 18, delta: -2.1,  bar: 58, color: "#A78BFA", msgs_in: 694,  msgs_out: 612,  avg_resp: "3m 44s", status: "degraded" },
  { id: "eml", name: "Email",      sessions: 126, pct: 10, delta: +5.3,  bar: 44, color: "#FBBF24", msgs_in: 312,  msgs_out: 291,  avg_resp: "8m 20s", status: "healthy" },
];

export interface DemoIntegration {
  name: string;
  icon: string;
  st: string;
  up: number;
  lat: number;
  calls: string;
  errors: string;
  plan: string;
}

export const DEMO_INTEGRATIONS: DemoIntegration[] = [
  { name: "Wuala API",         icon: "⬡", st: "healthy",  up: 99.9, lat: 142, calls: "24.7K", errors: "0.01%", plan: "Pro" },
  { name: "WhatsApp Business", icon: "✦", st: "healthy",  up: 99.7, lat: 89,  calls: "18.3K", errors: "0.03%", plan: "Business" },
  { name: "Meta Messenger",    icon: "◈", st: "degraded", up: 97.2, lat: 320, calls: "8.4K",  errors: "1.20%", plan: "Estándar" },
  { name: "SMTP / Email",      icon: "◉", st: "healthy",  up: 100,  lat: 45,  calls: "3.2K",  errors: "0.00%", plan: "Pro" },
];

export interface DemoAgent {
  name: string;
  av: string;
  cases: number;
  csat: number;
  avg: string;
  st: string;
  score: number;
  resolved: number;
  bot_rate: number;
  q: number;
}

export const DEMO_AGENTS: DemoAgent[] = [
  { name: "Ana García",   av: "AG", cases: 87, csat: 4.9, avg: "1m 45s", st: "online", score: 97, resolved: 82, bot_rate: 68, q: 5 },
  { name: "Carlos Ruiz",  av: "CR", cases: 74, csat: 4.7, avg: "2m 12s", st: "online", score: 89, resolved: 70, bot_rate: 62, q: 3 },
  { name: "Laura Medina", av: "LM", cases: 68, csat: 4.8, avg: "2m 03s", st: "busy",   score: 85, resolved: 64, bot_rate: 71, q: 8 },
  { name: "Pedro Torres", av: "PT", cases: 61, csat: 4.6, avg: "2m 38s", st: "online", score: 78, resolved: 55, bot_rate: 58, q: 2 },
  { name: "María López",  av: "ML", cases: 55, csat: 4.5, avg: "2m 51s", st: "away",   score: 71, resolved: 48, bot_rate: 55, q: 0 },
];

export interface DemoJourney {
  name: string;
  gender: "f" | "m";
  path: string[];
  status: string;
  color: string;
}

export const DEMO_JOURNEYS: DemoJourney[] = [
  { name: "Ana G.",    gender: "f", path: ["WhatsApp", "Bot IA", "Agente Ana", "Resuelto"],    status: "Completado", color: "#10B981" },
  { name: "Carlos M.", gender: "m", path: ["Web Widget", "Bot IA", "Escalación", "Ana G."],    status: "Activo",     color: "#F97316" },
  { name: "Elena R.",  gender: "f", path: ["Messenger", "Bot IA", "Base conocim.", "Cerrado"], status: "Completado", color: "#14B8A6" },
  { name: "Diego P.",  gender: "m", path: ["Email", "Agente Pedro", "API Wuala", "Procesado"], status: "Procesado",  color: "#FBBF24" },
  { name: "Sofía L.",  gender: "f", path: ["WhatsApp", "Bot IA", "Respuesta auto"],            status: "Completado", color: "#10B981" },
];

export interface DemoCliente {
  name: string;
  segment: string;
  convs: number;
  ultimo: string;
  canal: string;
}

export const DEMO_CLIENTES: DemoCliente[] = [
  { name: "Juan Rodríguez", segment: "VIP",        convs: 14, ultimo: "hace 2m",  canal: "WhatsApp" },
  { name: "Ana Martínez",   segment: "Recurrente", convs: 7,  ultimo: "hace 12m", canal: "Web Widget" },
  { name: "Luis Pérez",     segment: "Nuevo",      convs: 1,  ultimo: "hace 5m",  canal: "Email" },
  { name: "María Torres",   segment: "Recurrente", convs: 5,  ultimo: "hace 31m", canal: "WhatsApp" },
  { name: "Elena Sánchez",  segment: "VIP",        convs: 22, ultimo: "hace 1h",  canal: "Web Widget" },
  { name: "Diego Ramírez",  segment: "En riesgo",  convs: 3,  ultimo: "hace 1d",  canal: "Messenger" },
];

export interface DemoIntent {
  intent: string;
  count: number;
  resolved: number;
  color: string;
}

export const DEMO_INTENTS: DemoIntent[] = [
  { intent: "Consulta estado pedido", count: 342, resolved: 88, color: "#F97316" },
  { intent: "Cambio/devolución",      count: 198, resolved: 72, color: "#14B8A6" },
  { intent: "Soporte técnico",        count: 156, resolved: 65, color: "#A78BFA" },
  { intent: "Información producto",   count: 143, resolved: 94, color: "#FBBF24" },
  { intent: "Facturación / pagos",    count: 89,  resolved: 81, color: "#F43F5E" },
  { intent: "Saludo / bienvenida",    count: 75,  resolved: 100, color: "#10B981" },
];

export interface CityData {
  city: string;
  x: number;
  y: number;
  msgs: number;
  region: string;
}

export const COL_CITIES: CityData[] = [
  { city: "Bogotá",       x: 75,  y: 136, msgs: 420, region: "Cundinamarca" },
  { city: "Medellín",     x: 48,  y: 111, msgs: 310, region: "Antioquia" },
  { city: "Cali",         x: 34,  y: 157, msgs: 210, region: "Valle del Cauca" },
  { city: "Barranquilla", x: 62,  y: 34,  msgs: 185, region: "Atlántico" },
  { city: "Cartagena",    x: 50,  y: 44,  msgs: 140, region: "Bolívar" },
  { city: "Bucaramanga",  x: 92,  y: 97,  msgs: 95,  region: "Santander" },
  { city: "Pereira",      x: 46,  y: 134, msgs: 68,  region: "Risaralda" },
  { city: "Manizales",    x: 50,  y: 129, msgs: 60,  region: "Caldas" },
  { city: "Ibagué",       x: 58,  y: 141, msgs: 55,  region: "Tolima" },
];

export const MAX_CITY_MSGS = 420;

export interface PeakDay {
  day: string;
  msgs: number;
  wk: boolean;
}

export const PEAK_DAYS: PeakDay[] = [
  { day: "Lun", msgs: 342, wk: true },
  { day: "Mar", msgs: 418, wk: true },
  { day: "Mié", msgs: 389, wk: true },
  { day: "Jue", msgs: 456, wk: true },
  { day: "Vie", msgs: 512, wk: true },
  { day: "Sáb", msgs: 215, wk: false },
  { day: "Dom", msgs: 178, wk: false },
];
