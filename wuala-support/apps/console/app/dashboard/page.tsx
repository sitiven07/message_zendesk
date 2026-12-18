"use client";

import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { getTokens, login } from "../../lib/api";
import { useStats, useConversations, useAgents, useChannels, useIntegrations, useMessages, fmtSeconds, extractList, type ChannelItem, type IntegrationItem, type ConvItem, type MessageItem } from "../../lib/hooks";

/* ═══ UTILIDADES ═════════════════════════════════════════════════════════ */
function downloadCSV(rows: string[][], name: string) {
  const csv = rows.map(r => r.map(c => `"${String(c).replace(/"/g,'""')}"`).join(",")).join("\n");
  const a = Object.assign(document.createElement("a"), {
    href: URL.createObjectURL(new Blob(["\uFEFF"+csv], {type:"text/csv;charset=utf-8;"})),
    download: name,
  });
  document.body.appendChild(a); a.click(); document.body.removeChild(a);
}

/* ═══ SONIDO DE NOTIFICACIÓN ═════════════════════════════════════════════ */
function playNotifSound() {
  const off = typeof localStorage !== "undefined" && localStorage.getItem("ih-notif-sound") === "0";
  if (off) return;
  try {
    type ACtx = typeof AudioContext;
    const Ctx = window.AudioContext || (window as unknown as {webkitAudioContext:ACtx}).webkitAudioContext;
    const ctx = new Ctx();
    const osc = ctx.createOscillator(); const gain = ctx.createGain();
    osc.connect(gain); gain.connect(ctx.destination);
    osc.type = "sine";
    osc.frequency.setValueAtTime(880, ctx.currentTime);
    osc.frequency.exponentialRampToValueAtTime(1100, ctx.currentTime + 0.09);
    gain.gain.setValueAtTime(0.09, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.42);
    osc.start(); osc.stop(ctx.currentTime + 0.42);
  } catch {}
}

/* ═══ STATIC DEMO DATA ═══════════════════════════════════════════════════ */

function hdata(base: number, p1: number, p2: number, seed: number) {
  return Array.from({ length: 25 }, (_, i) => {
    const a = Math.exp(-0.5 * Math.pow((i - p1) / 2.5, 2));
    const b = Math.exp(-0.5 * Math.pow((i - p2) / 2.5, 2));
    return Math.round((base * (a * 0.9 + b * 0.7 + 0.15)) * (Math.sin(i * 7.3 + seed) * 0.08 + 1));
  });
}
const WA_H  = hdata(48, 10, 20, 1.1);
const WEB_H = hdata(38, 11, 16, 2.3);
const MSG_H = hdata(24, 12, 19, 0.7);
const EML_H = hdata(16,  9, 14, 3.2);

const DEMO_CHANNELS = [
  { id:"wa",  name:"WhatsApp",   sessions:548, pct:44, delta:+12.4, bar:88, color:"#F97316", msgs_in:1842, msgs_out:1654, avg_resp:"1m 12s", status:"healthy" },
  { id:"web", name:"Web Widget", sessions:349, pct:28, delta:+8.7,  bar:73, color:"#14B8A6", msgs_in:1120, msgs_out:980,  avg_resp:"2m 03s", status:"healthy" },
  { id:"msg", name:"Messenger",  sessions:224, pct:18, delta:-2.1,  bar:58, color:"#A78BFA", msgs_in:694,  msgs_out:612,  avg_resp:"3m 44s", status:"degraded" },
  { id:"eml", name:"Email",      sessions:126, pct:10, delta:+5.3,  bar:44, color:"#FBBF24", msgs_in:312,  msgs_out:291,  avg_resp:"8m 20s", status:"healthy" },
];
const DEMO_INTEGRATIONS = [
  { name:"Wuala API",         icon:"⬡", st:"healthy",  up:99.9, lat:142, calls:"24.7K", errors:"0.01%", plan:"Pro" },
  { name:"WhatsApp Business", icon:"✦", st:"healthy",  up:99.7, lat:89,  calls:"18.3K", errors:"0.03%", plan:"Business" },
  { name:"Meta Messenger",    icon:"◈", st:"degraded", up:97.2, lat:320, calls:"8.4K",  errors:"1.20%", plan:"Estándar" },
  { name:"SMTP / Email",      icon:"◉", st:"healthy",  up:100,  lat:45,  calls:"3.2K",  errors:"0.00%", plan:"Pro" },
];
const DEMO_AGENTS = [
  { name:"Ana García",   av:"AG", cases:87, csat:4.9, avg:"1m 45s", st:"online", score:97, resolved:82, bot_rate:68, q:5 },
  { name:"Carlos Ruiz",  av:"CR", cases:74, csat:4.7, avg:"2m 12s", st:"online", score:89, resolved:70, bot_rate:62, q:3 },
  { name:"Laura Medina", av:"LM", cases:68, csat:4.8, avg:"2m 03s", st:"busy",   score:85, resolved:64, bot_rate:71, q:8 },
  { name:"Pedro Torres", av:"PT", cases:61, csat:4.6, avg:"2m 38s", st:"online", score:78, resolved:55, bot_rate:58, q:2 },
  { name:"María López",  av:"ML", cases:55, csat:4.5, avg:"2m 51s", st:"away",   score:71, resolved:48, bot_rate:55, q:0 },
];
const DEMO_JOURNEYS = [
  { name:"Ana G.",    gender:"f" as const, path:["WhatsApp","Bot IA","Agente Ana","Resuelto"],    status:"Completado", color:"#10B981" },
  { name:"Carlos M.", gender:"m" as const, path:["Web Widget","Bot IA","Escalación","Ana G."],    status:"Activo",     color:"#F97316" },
  { name:"Elena R.",  gender:"f" as const, path:["Messenger","Bot IA","Base conocim.","Cerrado"], status:"Completado", color:"#14B8A6" },
  { name:"Diego P.",  gender:"m" as const, path:["Email","Agente Pedro","API Wuala","Procesado"], status:"Procesado",  color:"#FBBF24" },
  { name:"Sofía L.",  gender:"f" as const, path:["WhatsApp","Bot IA","Respuesta auto"],           status:"Completado", color:"#10B981" },
];
const DEMO_CLIENTES = [
  { name:"Juan Rodríguez", segment:"VIP",       convs:14, ultimo:"hace 2m",  canal:"WhatsApp" },
  { name:"Ana Martínez",   segment:"Recurrente",convs:7,  ultimo:"hace 12m", canal:"Web Widget" },
  { name:"Luis Pérez",     segment:"Nuevo",      convs:1,  ultimo:"hace 5m",  canal:"Email" },
  { name:"María Torres",   segment:"Recurrente",convs:5,  ultimo:"hace 31m", canal:"WhatsApp" },
  { name:"Elena Sánchez",  segment:"VIP",       convs:22, ultimo:"hace 1h",  canal:"Web Widget" },
  { name:"Diego Ramírez",  segment:"En riesgo", convs:3,  ultimo:"hace 1d",  canal:"Messenger" },
];
const DEMO_INTENTS = [
  { intent:"Consulta estado pedido", count:342, resolved:88, color:"#F97316" },
  { intent:"Cambio/devolución",      count:198, resolved:72, color:"#14B8A6" },
  { intent:"Soporte técnico",        count:156, resolved:65, color:"#A78BFA" },
  { intent:"Información producto",   count:143, resolved:94, color:"#FBBF24" },
  { intent:"Facturación / pagos",    count:89,  resolved:81, color:"#F43F5E" },
  { intent:"Saludo / bienvenida",    count:75,  resolved:100,color:"#10B981" },
];

/* ═══ HELPERS ════════════════════════════════════════════════════════════ */
function useCounter(target: number, dur = 1100, delay = 0) {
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

function buildPath(data: number[], W: number, H: number, padX = 24, padY = 16) {
  const max = Math.max(...data) || 1;
  const xs = data.map((_, i) => padX + (i / (data.length - 1)) * (W - padX * 2));
  const ys = data.map(v => padY + (H - padY * 2) * (1 - v / max));
  const line = xs.map((x, i) => {
    if (i === 0) return `M ${x.toFixed(1)} ${ys[i].toFixed(1)}`;
    const c = ((xs[i-1]+x)/2).toFixed(1);
    return `C ${c} ${ys[i-1].toFixed(1)} ${c} ${ys[i].toFixed(1)} ${x.toFixed(1)} ${ys[i].toFixed(1)}`;
  }).join(" ");
  const BL = padY + H - padY * 2;
  return { line, area: `${line} L ${xs[xs.length-1].toFixed(1)} ${BL} L ${xs[0].toFixed(1)} ${BL} Z`, xs, ys };
}

function elapsed(ts: string | null): string {
  if (!ts) return "—";
  const s = Math.round((Date.now() - new Date(ts).getTime()) / 1000);
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  if (m < 60) return `${m}m`;
  return `${Math.floor(m / 60)}h`;
}

function chanLabel(ch?: string | null): string {
  const m: Record<string,string> = {whatsapp:"WhatsApp",web:"Web Widget",widget:"Web Widget",messenger:"Messenger",email:"Email"};
  return m[(ch||"").toLowerCase()] ?? ch ?? "—";
}
function chanColor(ch?: string | null): string {
  const m: Record<string,string> = {whatsapp:"#22D3EE",web:"#10B981",widget:"#10B981",messenger:"#F59E0B",email:"#8B5CF6"};
  return m[(ch||"").toLowerCase()] ?? "#64748B";
}
function convStatus(st: string): string {
  if (st === "open" || st === "assigned") return "abierta";
  if (st === "queued") return "en_cola";
  if (st === "resolved" || st === "closed") return "resuelta";
  return st;
}
function initials(name: string): string {
  return name.split(" ").slice(0,2).map(w => w[0]??"").join("").toUpperCase();
}

/* ═══ ICONS — iconografía humana y clara ══════════════════════════════════ */
const IC = {
  /* Navegación — más redondeados y expresivos */
  grid:  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/></svg>,
  wave:  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M2 12 C4 8 6 8 8 12 C10 16 12 16 14 12 C16 8 18 8 20 12"/><path d="M2 18 C4 14 6 14 8 18" opacity=".35"/></svg>,
  user:  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="8" r="4"/><path d="M4 20c0-4 3.6-7 8-7s8 3 8 7"/></svg>,
  msg:   <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/><line x1="9" y1="10" x2="15" y2="10" strokeOpacity=".5"/><line x1="9" y1="13" x2="12" y2="13" strokeOpacity=".35"/></svg>,
  bot:   <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><rect x="3" y="8" width="18" height="13" rx="3"/><circle cx="9" cy="13" r="1.2" fill="currentColor"/><circle cx="15" cy="13" r="1.2" fill="currentColor"/><path d="M9 17h6"/><path d="M12 2v4M9.5 2h5"/></svg>,
  agent: <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M3 18v-6a9 9 0 0 1 18 0v6"/><path d="M21 19a2 2 0 0 1-2 2h-1a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2h3z"/><path d="M3 19a2 2 0 0 0 2 2h1a2 2 0 0 0 2-2v-3a2 2 0 0 0-2-2H3z"/></svg>,
  chart: <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M3 20h18"/><rect x="5" y="12" width="4" height="8" rx="1"/><rect x="10" y="6" width="4" height="14" rx="1"/><rect x="15" y="9" width="4" height="11" rx="1"/></svg>,
  link:  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>,
  cog:   <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 0 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 0 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 0 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 0 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>,
  /* Acciones */
  sun:   <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"/></svg>,
  moon:  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>,
  send:  <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M22 2L11 13"/><path d="M22 2L15 22l-4-9-9-4 20-7z"/></svg>,
  refresh:<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/></svg>,
  embed: <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>,
  close: <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>,
  copy:  <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>,
  download:<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>,
  /* Nuevos */
  bell:  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>,
  palette:<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><circle cx="13.5" cy="6.5" r="1"/><circle cx="17.5" cy="10.5" r="1"/><circle cx="8.5" cy="7.5" r="1"/><circle cx="6.5" cy="12.5" r="1"/><path d="M12 2C6.5 2 2 6.5 2 12s4.5 10 10 10c.926 0 1.648-.746 1.648-1.688 0-.437-.18-.835-.437-1.125-.29-.289-.438-.652-.438-1.125 0-.9.776-1.562 1.688-1.562h2.012C19.776 16.5 22 14.276 22 11.5 22 6.253 17.523 2 12 2z"/></svg>,
  lock:  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>,
  map:   <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><polygon points="1 6 1 22 8 18 16 22 23 18 23 2 16 6 8 2 1 6"/><line x1="8" y1="2" x2="8" y2="18"/><line x1="16" y1="6" x2="16" y2="22"/></svg>,
  heart: <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"/></svg>,
  star:  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/></svg>,
};
const NAV = [
  { label:"Panel General",     icon:IC.grid  },
  { label:"Canales Integrados",icon:IC.wave  },
  { label:"Clientes (CDP)",    icon:IC.user  },
  { label:"Conversaciones",    icon:IC.msg   },
  { label:"Bot & IA",          icon:IC.bot   },
  { label:"Agentes",           icon:IC.agent },
  { label:"Reportes",          icon:IC.chart },
  { label:"Integraciones",     icon:IC.link  },
  { label:"Widget & Iframe",   icon:IC.embed },
  { label:"Configuración",     icon:IC.cog   },
];

/* ═══ SHARED PRIMITIVES ══════════════════════════════════════════════════ */
function IhungoLogo({ size=32 }:{size?:number}) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" fill="none" aria-label="Ihungo Channel">
      <defs>
        <linearGradient id="lg1" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stopColor="var(--accent)"/><stop offset="100%" stopColor="#6366F1"/></linearGradient>
        <filter id="gw"><feGaussianBlur stdDeviation="1.8" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
      </defs>
      <path d="M5 24 Q11 13 17 24 Q23 35 29 24 Q35 13 43 24" stroke="url(#lg1)" strokeWidth="3" strokeLinecap="round" fill="none" filter="url(#gw)"/>
      <path d="M5 32 Q11 21 17 32 Q23 43 29 32 Q35 21 43 32" stroke="url(#lg1)" strokeWidth="1.8" strokeLinecap="round" fill="none" opacity="0.4"/>
      <circle cx="24" cy="24" r="3.2" fill="var(--accent)" filter="url(#gw)"/>
    </svg>
  );
}

function Card({children,style,delay=0,pad="20px 22px"}:{children:ReactNode;style?:CSSProperties;delay?:number;pad?:string}) {
  return (
    <section style={{background:"var(--surface)",border:"1px solid var(--border)",borderRadius:14,backdropFilter:"blur(16px)",animation:`fadeInUp 0.45s ease ${delay}ms both`,padding:pad,...style}}>
      {children}
    </section>
  );
}
function SH({title,sub,right}:{title:string;sub?:string;right?:ReactNode}) {
  return (
    <div style={{display:"flex",justifyContent:"space-between",alignItems:"flex-start",marginBottom:sub?16:12}}>
      <div>
        <div style={{fontSize:13,fontWeight:700,color:"var(--text-1)",letterSpacing:0.5,textTransform:"uppercase"}}>{title}</div>
        {sub&&<div style={{fontSize:12,color:"var(--text-4)",marginTop:3}}>{sub}</div>}
      </div>
      {right}
    </div>
  );
}
function PageTitle({title,sub}:{title:string;sub:string}) {
  return (
    <div style={{marginBottom:22,animation:"fadeInUp 0.4s ease 0.05s both"}}>
      <h1 style={{fontSize:26,fontWeight:700,color:"var(--text-1)",letterSpacing:-0.5}}>{title}</h1>
      <p style={{fontSize:14,color:"var(--text-4)",marginTop:4}}>{sub}</p>
    </div>
  );
}
function StatusDot({st}:{st:string}) {
  const c = st==="healthy"?"#10B981":st==="degraded"?"#F59E0B":"#EF4444";
  const l = st==="healthy"?"Operativo":st==="degraded"?"Degradado":"Caído";
  return (
    <div style={{display:"flex",alignItems:"center",gap:5}}>
      <div style={{width:7,height:7,borderRadius:"50%",background:c,boxShadow:`0 0 6px ${c}`,animation:st==="healthy"?"pulse 2s infinite":"none"}}/>
      <span style={{fontSize:13,color:c}}>{l}</span>
    </div>
  );
}
function Bar({value,color,delay=0}:{value:number;color:string;delay?:number}) {
  const [w,setW]=useState(0);
  useEffect(()=>{const t=setTimeout(()=>setW(value),delay+300);return()=>clearTimeout(t);},[value,delay]);
  return (
    <div style={{height:7,background:"var(--surface-alt2)",borderRadius:5,overflow:"hidden"}}>
      <div style={{height:"100%",borderRadius:5,background:`linear-gradient(90deg,${color}99,${color})`,width:`${w}%`,transition:`width 1s cubic-bezier(0.4,0,0.2,1) ${delay}ms`,boxShadow:`0 0 8px ${color}45`}}/>
    </div>
  );
}
function ChannelChip({name,color}:{name:string;color:string}) {
  return (
    <div style={{display:"inline-flex",alignItems:"center",gap:6,padding:"3px 10px",borderRadius:6,background:`${color}18`,border:`1px solid ${color}30`}}>
      <div style={{width:6,height:6,borderRadius:"50%",background:color,boxShadow:`0 0 5px ${color}`}}/>
      <span style={{fontSize:13,color:"var(--text-1)",fontWeight:500}}>{name}</span>
    </div>
  );
}
function StatusBadge({status}:{status:string}) {
  const cfg:{[k:string]:{bg:string;color:string;label:string}} = {
    abierta:  {bg:"rgba(249,115,22,0.12)", color:"#F97316",label:"Abierta"},
    bot:      {bg:"rgba(167,139,250,0.12)",color:"#A78BFA",label:"Con bot"},
    en_cola:  {bg:"rgba(251,191,36,0.14)", color:"#D97706",label:"En cola"},
    resuelta: {bg:"rgba(16,185,129,0.14)", color:"#10B981",label:"Resuelta"},
  };
  const c = cfg[status]??cfg.abierta;
  return <span style={{fontSize:12,fontWeight:600,padding:"3px 10px",borderRadius:20,background:c.bg,color:c.color}}>{c.label}</span>;
}
function Gauge({value,color}:{value:number;color:string}) {
  const r=26,C=2*Math.PI*r;
  return (
    <svg width="68" height="68" viewBox="0 0 68 68" aria-hidden="true">
      <circle cx="34" cy="34" r={r} fill="none" stroke="var(--surface-alt2)" strokeWidth="6"/>
      <circle cx="34" cy="34" r={r} fill="none" stroke={color} strokeWidth="6"
        strokeDasharray={`${(value/100)*C} ${C}`} strokeDashoffset={C/4} strokeLinecap="round"
        style={{transition:"stroke-dasharray 1.2s cubic-bezier(0.4,0,0.2,1) 0.3s",filter:`drop-shadow(0 0 6px ${color})`}}/>
      <text x="34" y="34" dominantBaseline="central" textAnchor="middle" fontSize="12" fontWeight="700" fill="var(--text-1)">{value}%</text>
    </svg>
  );
}
function Spinner() {
  return <div style={{width:20,height:20,border:"2px solid var(--border)",borderTop:"2px solid var(--accent)",borderRadius:"50%",animation:"spin 0.8s linear infinite",margin:"40px auto"}}/>;
}

/* ═══ LOGIN MODAL ════════════════════════════════════════════════════════ */
function LoginModal({onLogin}:{onLogin:()=>void}) {
  const [user,setUser]=useState(""); const [pass,setPass]=useState("");
  const [err,setErr]=useState<string|null>(null); const [busy,setBusy]=useState(false);
  async function submit(e:React.FormEvent){
    e.preventDefault(); setBusy(true); setErr(null);
    try{ await login(user,pass); onLogin(); }
    catch(ex){ setErr((ex as Error).message); }
    finally{ setBusy(false); }
  }
  const inp:CSSProperties={border:"1px solid rgba(42,54,79,.9)",borderRadius:10,padding:"11px 14px",background:"rgba(11,17,32,.55)",color:"#f1f5f9",fontSize:13,outline:"none",width:"100%",fontFamily:"Inter,system-ui,sans-serif"};
  return (
    <div style={{position:"fixed",inset:0,zIndex:9999,display:"flex",alignItems:"center",justifyContent:"center",background:"rgba(0,0,0,0.78)",backdropFilter:"blur(12px)"}}>
      <form onSubmit={submit} style={{width:400,display:"flex",flexDirection:"column",gap:20,background:"rgba(21,30,50,.96)",backdropFilter:"blur(24px)",border:"1px solid rgba(42,54,79,.9)",borderTop:"1px solid rgba(34,211,238,.22)",borderRadius:20,padding:"40px 36px",boxShadow:"0 24px 64px rgba(0,0,0,.7)",animation:"fadeInUp 0.35s ease"}}>
        <div style={{display:"flex",alignItems:"center",gap:14}}>
          <div style={{width:46,height:46,borderRadius:13,background:"rgba(34,211,238,0.08)",border:"1px solid rgba(34,211,238,0.3)",display:"flex",alignItems:"center",justifyContent:"center",boxShadow:"0 0 22px rgba(34,211,238,.3)"}}>
            <svg width="28" height="28" viewBox="0 0 48 48" fill="none"><defs><linearGradient id="mlg" x1="0" y1="0" x2="1" y2="1"><stop offset="0%" stopColor="#22D3EE"/><stop offset="100%" stopColor="#6366F1"/></linearGradient></defs><path d="M5 24 Q11 13 17 24 Q23 35 29 24 Q35 13 43 24" stroke="url(#mlg)" strokeWidth="3.5" strokeLinecap="round" fill="none"/><circle cx="24" cy="24" r="3.5" fill="#22D3EE"/></svg>
          </div>
          <div><div style={{fontSize:17,fontWeight:800,letterSpacing:"-.3px",color:"#f1f5f9"}}>ihungo <span style={{color:"#22d3ee"}}>channel</span></div><div style={{fontSize:11,color:"#64748B"}}>Acceso al panel de control</div></div>
        </div>
        <div style={{display:"flex",flexDirection:"column",gap:7}}>
          <span style={{fontSize:10,fontWeight:700,letterSpacing:".08em",textTransform:"uppercase",color:"#64748B"}}>USUARIO</span>
          <input value={user} onChange={e=>setUser(e.target.value)} placeholder="nombre.agente" required autoFocus autoComplete="username" style={inp}/>
        </div>
        <div style={{display:"flex",flexDirection:"column",gap:7}}>
          <span style={{fontSize:10,fontWeight:700,letterSpacing:".08em",textTransform:"uppercase",color:"#64748B"}}>CONTRASEÑA</span>
          <input type="password" value={pass} onChange={e=>setPass(e.target.value)} placeholder="••••••••" required autoComplete="current-password" style={inp}/>
        </div>
        {err&&<div style={{background:"rgba(239,68,68,.1)",border:"1px solid rgba(239,68,68,.3)",borderRadius:8,padding:"10px 14px",fontSize:12,color:"#fca5a5"}}>{err}</div>}
        <button disabled={busy} style={{width:"100%",padding:"13px 0",fontSize:14,fontWeight:700,borderRadius:10,border:"none",background:busy?"rgba(34,211,238,.5)":"#22d3ee",color:"#0b1120",cursor:busy?"not-allowed":"pointer",boxShadow:"0 4px 20px rgba(34,211,238,.3)",fontFamily:"inherit"}}>{busy?"Autenticando…":"Ingresar al sistema"}</button>
      </form>
    </div>
  );
}

/* ═══ SLIDE-OVER GENÉRICO ════════════════════════════════════════════════ */
function SlideOver({title,sub,onClose,children}:{title:string;sub?:string;onClose:()=>void;children:ReactNode}) {
  return (
    <div style={{position:"fixed",inset:0,zIndex:800,display:"flex"}}>
      <div style={{flex:1,background:"rgba(0,0,0,0.5)",backdropFilter:"blur(4px)"}} onClick={onClose}/>
      <div style={{width:440,background:"var(--surface-nav)",borderLeft:"1px solid var(--border)",display:"flex",flexDirection:"column",overflow:"hidden",animation:"slideInRight 0.25s cubic-bezier(0.4,0,0.2,1)"}}>
        <div style={{display:"flex",justifyContent:"space-between",alignItems:"flex-start",padding:"24px 28px 20px",borderBottom:"1px solid var(--border)",flexShrink:0}}>
          <div>
            <div style={{fontSize:15,fontWeight:700,color:"var(--text-1)"}}>{title}</div>
            {sub&&<div style={{fontSize:11,color:"var(--text-4)",marginTop:4}}>{sub}</div>}
          </div>
          <button onClick={onClose} style={{background:"none",border:"none",cursor:"pointer",color:"var(--text-3)",padding:4,display:"flex"}}>{IC.close}</button>
        </div>
        <div style={{flex:1,overflowY:"auto",padding:"24px 28px"}}>{children}</div>
      </div>
    </div>
  );
}
function FormRow({label,children}:{label:string;children:ReactNode}) {
  return (
    <div style={{marginBottom:18}}>
      <div style={{fontSize:12,fontWeight:700,letterSpacing:".08em",textTransform:"uppercase",color:"var(--text-4)",marginBottom:7}}>{label}</div>
      {children}
    </div>
  );
}
function FormInput({value,onChange,placeholder,type="text"}:{value:string;onChange:(v:string)=>void;placeholder?:string;type?:string}) {
  return <input type={type} value={value} onChange={e=>onChange(e.target.value)} placeholder={placeholder} style={{width:"100%",padding:"10px 14px",borderRadius:8,border:"1px solid var(--border)",background:"var(--surface-alt)",color:"var(--text-1)",fontSize:14,fontFamily:"'Plus Jakarta Sans',system-ui,sans-serif",outline:"none"}}/>;
}
function FormToggle({label,desc,value,onChange}:{label:string;desc?:string;value:boolean;onChange:(v:boolean)=>void}) {
  return (
    <div style={{display:"flex",justifyContent:"space-between",alignItems:"center",padding:"12px 0",borderBottom:"1px solid var(--border-subtle)"}}>
      <div><div style={{fontSize:14,color:"var(--text-1)",fontWeight:500}}>{label}</div>{desc&&<div style={{fontSize:12,color:"var(--text-4)",marginTop:2}}>{desc}</div>}</div>
      <div onClick={()=>onChange(!value)} style={{width:38,height:20,borderRadius:10,background:value?"var(--accent)":"var(--surface-alt2)",border:"1px solid var(--border)",cursor:"pointer",position:"relative",flexShrink:0,transition:"background 0.2s"}}>
        <div style={{position:"absolute",top:2,left:value?18:2,width:14,height:14,borderRadius:"50%",background:"#fff",transition:"left 0.2s",boxShadow:"0 1px 4px rgba(0,0,0,0.3)"}}/>
      </div>
    </div>
  );
}

/* ═══ SIDEBAR ════════════════════════════════════════════════════════════ */
function Sidebar({sel,setSel}:{sel:number;setSel:(n:number)=>void}) {
  return (
    <nav style={{width:240,flexShrink:0,background:"var(--surface-nav)",borderRight:"1px solid var(--border)",display:"flex",flexDirection:"column",paddingTop:24,gap:2}}>
      {NAV.map((n,i)=>(
        <button key={i} onClick={()=>setSel(i)} style={{
          display:"flex",alignItems:"center",gap:14,padding:"13px 22px",border:"none",cursor:"pointer",
          background:sel===i?"var(--accent-bg)":"transparent",
          borderLeft:sel===i?"3px solid var(--accent)":"3px solid transparent",
          color:sel===i?"var(--accent)":"var(--text-3)",
          fontSize:14,fontWeight:sel===i?600:400,fontFamily:"inherit",textAlign:"left",
          transition:"all 0.18s ease",
        }}>
          <span style={{opacity:sel===i?1:0.6,flexShrink:0,display:"flex",transform:"scale(1.3)",transformOrigin:"center"}}>{n.icon}</span>
          {n.label}
        </button>
      ))}
      <div style={{marginTop:"auto",padding:"16px 18px",borderTop:"1px solid var(--border-subtle)"}}>
        <div style={{display:"flex",alignItems:"center",gap:8,marginBottom:10}}>
          <IhungoLogo size={20}/>
          <div>
            <div style={{fontSize:13,fontWeight:700,color:"var(--text-2)"}}>Ihungo Channel</div>
            <div style={{fontSize:11,color:"var(--text-4)"}}>v0.1 · Panel de control</div>
          </div>
        </div>
        <div style={{display:"flex",alignItems:"center",gap:5,marginBottom:10}}>
          <div style={{width:6,height:6,borderRadius:"50%",background:"#10B981",animation:"pulse 2s infinite",flexShrink:0}}/>
          <span style={{fontSize:11,color:"#10B981",fontWeight:600}}>Sistema operativo</span>
        </div>
        <button onClick={()=>setSel(9)} style={{width:"100%",display:"flex",alignItems:"center",gap:7,padding:"9px 12px",borderRadius:9,border:"1px solid var(--border)",background:"var(--surface-alt)",color:"var(--text-3)",fontSize:12,cursor:"pointer",fontFamily:"inherit",transition:"all 0.15s"}}>
          <span>⚙️</span> Configuración del workspace
        </button>
      </div>
    </nav>
  );
}

/* ═══ CLOCK ══════════════════════════════════════════════════════════════ */
function Clock() {
  const [date,setDate]=useState("");
  const [time,setTime]=useState("");
  useEffect(()=>{
    const upd=()=>{
      setDate(new Date().toLocaleDateString("es-CO",{weekday:"short",day:"numeric",month:"short"}));
      setTime(new Date().toLocaleTimeString("es-CO",{hour:"2-digit",minute:"2-digit"}));
    };
    upd();
    const id=setInterval(upd,1000);
    return()=>clearInterval(id);
  },[]);
  if(!date) return <span style={{minWidth:140,display:"inline-block"}}/>;
  return <span>{date}, {time}</span>;
}

/* ══════════════════════════════════════════════════════════════════════════
   COLOMBIA HEAT MAP + PEAK DAYS
══════════════════════════════════════════════════════════════════════════ */
const COL_CITIES = [
  {city:"Bogotá",      x:75,  y:136, msgs:420, region:"Cundinamarca"},
  {city:"Medellín",    x:48,  y:111, msgs:310, region:"Antioquia"},
  {city:"Cali",        x:34,  y:157, msgs:210, region:"Valle del Cauca"},
  {city:"Barranquilla",x:62,  y:34,  msgs:185, region:"Atlántico"},
  {city:"Cartagena",   x:50,  y:44,  msgs:140, region:"Bolívar"},
  {city:"Bucaramanga", x:92,  y:97,  msgs:95,  region:"Santander"},
  {city:"Pereira",     x:46,  y:134, msgs:68,  region:"Risaralda"},
  {city:"Manizales",   x:50,  y:129, msgs:60,  region:"Caldas"},
  {city:"Ibagué",      x:58,  y:141, msgs:55,  region:"Tolima"},
];
const MAX_CITY_MSGS = 420;

function cityHeatColor(msgs: number): string {
  const t = msgs / MAX_CITY_MSGS;
  if (t > 0.80) return "#0C4A6E";
  if (t > 0.60) return "#0369A1";
  if (t > 0.40) return "#0891B2";
  if (t > 0.20) return "#22D3EE";
  return "#67E8F9";
}
function cityR(msgs: number): number { return 7 + Math.sqrt(msgs / MAX_CITY_MSGS) * 15; }

function TopCiudades() {
  const [hov,setHov]=useState<string|null>(null);
  const [ready,setReady]=useState(false);
  useEffect(()=>{const t=setTimeout(()=>setReady(true),450);return()=>clearTimeout(t);},[]);
  const total=COL_CITIES.reduce((s,c)=>s+c.msgs,0);
  return (
    <Card pad="20px 22px" delay={560}>
      <SH title="Ciudades · Colombia" sub="Volumen de mensajes este mes"/>
      <div style={{display:"flex",flexDirection:"column",gap:11}}>
        {COL_CITIES.map((c,i)=>{
          const pct=Math.round((c.msgs/total)*100);
          const col=cityHeatColor(c.msgs);
          const isHov=hov===c.city;
          return (
            <div key={c.city} onMouseEnter={()=>setHov(c.city)} onMouseLeave={()=>setHov(null)}
              style={{opacity:hov&&!isHov?0.45:1,transition:"opacity 0.15s",cursor:"default"}}>
              <div style={{display:"flex",alignItems:"center",gap:9,marginBottom:5}}>
                <span style={{fontSize:11,fontWeight:700,color:"var(--text-4)",width:16,textAlign:"right",flexShrink:0}}>{i+1}</span>
                <div style={{width:8,height:8,borderRadius:"50%",background:col,boxShadow:`0 0 5px ${col}`,flexShrink:0}}/>
                <span style={{fontSize:13,fontWeight:isHov?700:500,color:"var(--text-1)",flex:1}}>{c.city}</span>
                <span style={{fontSize:11,color:"var(--text-3)",minWidth:28,textAlign:"right"}}>{pct}%</span>
                <span style={{fontSize:13,fontWeight:700,color:col,minWidth:36,textAlign:"right"}}>{c.msgs.toLocaleString()}</span>
              </div>
              <div style={{height:6,background:"var(--surface-alt2)",borderRadius:4,overflow:"hidden",marginLeft:33}}>
                <div style={{height:"100%",borderRadius:4,background:`linear-gradient(90deg,${col}70,${col})`,
                  width:ready?`${(c.msgs/MAX_CITY_MSGS)*100}%`:"0%",
                  transition:`width 0.9s cubic-bezier(0.4,0,0.2,1) ${i*80}ms`,
                  boxShadow:`0 0 6px ${col}50`}}/>
              </div>
            </div>
          );
        })}
      </div>
      <div style={{marginTop:16,paddingTop:12,borderTop:"1px solid var(--border-subtle)",
        display:"flex",justifyContent:"space-between",alignItems:"center"}}>
        <div style={{display:"flex",alignItems:"center",gap:6}}>
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="var(--text-4)" strokeWidth="2" strokeLinecap="round"><polygon points="1 6 1 22 8 18 16 22 23 18 23 2 16 6 8 2 1 6"/></svg>
          <span style={{fontSize:11,color:"var(--text-4)"}}>9 ciudades · Colombia</span>
        </div>
        <span style={{fontSize:15,fontWeight:800,color:"var(--text-1)"}}>{total.toLocaleString()} <span style={{fontSize:11,fontWeight:400,color:"var(--text-4)"}}>msgs</span></span>
      </div>
    </Card>
  );
}

const PEAK_DAYS = [
  {day:"Lun", msgs:342, wk:true},
  {day:"Mar", msgs:418, wk:true},
  {day:"Mié", msgs:389, wk:true},
  {day:"Jue", msgs:456, wk:true},
  {day:"Vie", msgs:512, wk:true},
  {day:"Sáb", msgs:215, wk:false},
  {day:"Dom", msgs:178, wk:false},
];

function PeakDaysChart() {
  const [hovDay, setHovDay] = useState<string|null>(null);
  const [vis, setVis] = useState(false);
  useEffect(()=>{const t=setTimeout(()=>setVis(true),400);return()=>clearTimeout(t);},[]);
  const maxMsgs = Math.max(...PEAK_DAYS.map(d=>d.msgs));
  const W=300, H=130, padX=18, padY=14;
  const barW=(W-padX*2)/PEAK_DAYS.length;

  function barColor(d:{msgs:number;wk:boolean}) {
    if (!d.wk) return "#A78BFA";
    const t = d.msgs / maxMsgs;
    if (t > 0.9) return "#EA580C";
    if (t > 0.7) return "#F97316";
    return "#FB923C";
  }

  return (
    <Card pad="20px 22px" delay={640}>
      <SH title="Días con más actividad" sub="Picos de conversaciones · semana actual"/>
      <svg width="100%" viewBox={`0 0 ${W} ${H+32}`} style={{overflow:"visible"}} aria-label="Gráfico de barras de mensajes por día">
        {/* Grid lines */}
        {[0,0.5,1].map((t,i)=>{
          const y=padY+(1-t)*(H-padY*2);
          return <g key={i}><line x1={padX} y1={y} x2={W-padX} y2={y} stroke="var(--border-subtle)" strokeWidth="1"/><text x={padX-4} y={y+3} textAnchor="end" fontSize="8" fill="var(--text-4)">{Math.round(t*maxMsgs)}</text></g>;
        })}
        {PEAK_DAYS.map((d,i)=>{
          const barH = vis ? (d.msgs/maxMsgs)*(H-padY*2) : 0;
          const x = padX + i*barW + barW*0.18;
          const bw = barW*0.64;
          const y = padY + (H-padY*2) - barH;
          const col = barColor(d);
          const isHov = hovDay===d.day;
          return (
            <g key={d.day} onMouseEnter={()=>setHovDay(d.day)} onMouseLeave={()=>setHovDay(null)} style={{cursor:"pointer"}}>
              <rect x={x} y={y} width={bw} height={Math.max(barH,2)} rx="4"
                fill={col} opacity={isHov?1:0.82}
                style={{transition:`y 0.9s cubic-bezier(0.4,0,0.2,1) ${i*60}ms,height 0.9s cubic-bezier(0.4,0,0.2,1) ${i*60}ms`}}/>
              {isHov && <text x={x+bw/2} y={y-5} textAnchor="middle" fontSize="9" fill={col} fontWeight="700">{d.msgs}</text>}
              <text x={x+bw/2} y={H+padY+10} textAnchor="middle" fontSize="9.5" fill={d.wk?"var(--text-3)":"#A78BFA"} fontWeight={isHov?700:400}>{d.day}</text>
              {d.msgs===maxMsgs&&<text x={x+bw/2} y={y-14} textAnchor="middle" fontSize="8" fill={col}>🔥</text>}
            </g>
          );
        })}
      </svg>
      <div style={{display:"flex",gap:16,marginTop:4,fontSize:9,color:"var(--text-4)"}}>
        <div style={{display:"flex",alignItems:"center",gap:4}}><div style={{width:12,height:4,borderRadius:2,background:"#F97316"}}/> Día laboral</div>
        <div style={{display:"flex",alignItems:"center",gap:4}}><div style={{width:12,height:4,borderRadius:2,background:"#A78BFA"}}/> Fin de semana</div>
        <div style={{marginLeft:"auto",fontStyle:"italic"}}>{hovDay ? `${PEAK_DAYS.find(d=>d.day===hovDay)?.msgs} mensajes` : "Pasa el cursor"}</div>
      </div>
    </Card>
  );
}

/* ══════════════════════════════════════════════════════════════════════════
   VIEW 0 · PANEL GENERAL
══════════════════════════════════════════════════════════════════════════ */
function ViewPanelGeneral() {
  const { data: stats } = useStats();
  const [chartReady,setChartReady]=useState(false);
  const [journeyVis,setJourneyVis]=useState(false);
  const [tblReady,setTblReady]=useState(false);
  const [nowHour,setNowHour]=useState(0);
  useEffect(()=>{
    const t1=setTimeout(()=>setChartReady(true),350);
    const t2=setTimeout(()=>setJourneyVis(true),300);
    const t3=setTimeout(()=>setTblReady(true),400);
    setNowHour(new Date().getHours());
    return()=>{clearTimeout(t1);clearTimeout(t2);clearTimeout(t3);};
  },[]);
  const W=420,H=160;
  const SERIES=[{label:"WhatsApp",data:WA_H,color:"#F97316"},{label:"Web Widget",data:WEB_H,color:"#14B8A6"},{label:"Messenger",data:MSG_H,color:"#A78BFA"},{label:"Email",data:EML_H,color:"#FBBF24"}];
  const paths=SERIES.map(s=>buildPath(s.data,W,H,20,12));
  const [tip,setTip]=useState<{x:number;h:number}|null>(null);

  const opened = stats?.today.opened ?? 1247;
  const resolved = stats?.today.resolved ?? 893;
  const botRes  = stats?.today.resolved_by_bot ?? 0;
  const botRate = resolved>0?Math.round((botRes/resolved)*100):68;
  const avgWait = stats?.today.avg_wait_seconds;
  const agentsOnline = stats?.agents_online ?? 0;
  const isLive = !!stats;

  return (
    <div style={{padding:"20px 24px 32px"}}>
      <PageTitle title="Panel General" sub={isLive?"Datos en tiempo real del backend · API conectada":"Visión consolidada · métricas en tiempo real"}/>
      {isLive&&<div style={{display:"inline-flex",alignItems:"center",gap:6,marginBottom:16,padding:"4px 12px",borderRadius:20,background:"rgba(16,185,129,0.12)",border:"1px solid rgba(16,185,129,0.25)",fontSize:10,color:"#10B981",fontWeight:600}}><div style={{width:6,height:6,borderRadius:"50%",background:"#10B981",animation:"pulse 2s infinite"}}/>API Conectada · Tiempo real</div>}
      {/* KPIs */}
      <div style={{display:"grid",gridTemplateColumns:"repeat(5,1fr)",gap:12,marginBottom:18}}>
        {[
          {label:"Interacciones hoy",   main:opened.toLocaleString(), delta:12.4, visual:<Gauge value={Math.min(100,Math.round(opened/20))} color="var(--accent)"/>, accent:"var(--accent)"},
          {label:"T. espera promedio",  main:avgWait!=null?fmtSeconds(avgWait):"2m 14s",  sub:"Tiempo en cola", visual:<Gauge value={avgWait!=null?Math.max(0,100-Math.round(avgWait/3)):82} color="#10B981"/>, accent:"#10B981"},
          {label:"Resueltas hoy",       main:resolved.toString(), sub:opened>0?`${Math.round(resolved/opened*100)}%`:"98.4%", visual:<Gauge value={opened>0?Math.round(resolved/opened*100):98} color="var(--accent)"/>, accent:"var(--accent)"},
          {label:"Contención bot",      main:`${botRate}%`, sub:"IA activa", visual:<Gauge value={botRate} color="#A78BFA"/>, accent:"#A78BFA"},
          {label:"Agentes en línea",    main:isLive?agentsOnline.toString():"5", sub:"disponibles", visual:<Gauge value={isLive?Math.min(100,agentsOnline*20):60} color="#F59E0B"/>, accent:"#F59E0B"},
        ].map((k,i)=>(
          <Card key={i} delay={80+i*70} pad="18px 20px" style={{position:"relative",overflow:"hidden"}}>
            <div style={{position:"absolute",top:0,left:0,right:0,height:2,background:`linear-gradient(90deg,transparent,${k.accent}55,transparent)`}}/>
            <div style={{fontSize:11,color:"var(--text-3)",letterSpacing:1,textTransform:"uppercase",marginBottom:8}}>{k.label}</div>
            <div style={{display:"flex",alignItems:"center",justifyContent:"space-between",gap:8}}>
              <div>
                <div style={{fontSize:26,fontWeight:700,color:"var(--text-1)",lineHeight:1.1,letterSpacing:-0.8}}>{k.main}</div>
                {k.sub&&<div style={{fontSize:10,color:"var(--text-3)",marginTop:4}}>{k.sub}</div>}
                {k.delta!=null&&<div style={{fontSize:10,fontWeight:600,marginTop:6,display:"inline-block",padding:"2px 7px",borderRadius:20,background:k.delta>=0?"rgba(16,185,129,0.14)":"rgba(239,68,68,0.14)",color:k.delta>=0?"#10B981":"#EF4444"}}>{k.delta>=0?"▲":"▼"} {Math.abs(k.delta)}% vs ayer</div>}
              </div>
              {k.visual}
            </div>
          </Card>
        ))}
      </div>
      {/* Channel table + integrations */}
      <div style={{display:"grid",gridTemplateColumns:"1fr 420px",gap:14,marginBottom:14}}>
        <Card delay={300} pad="18px 20px">
          <SH title="Rendimiento por canal (en vivo)" sub="Sesiones activas · volumen · tendencia"
            right={<div style={{display:"flex",alignItems:"center",gap:6,fontSize:10,color:"var(--accent)",padding:"3px 10px",borderRadius:20,background:"var(--accent-bg)",border:"1px solid var(--border)"}}><div style={{width:6,height:6,borderRadius:"50%",background:"#10B981",animation:"pulse 1.5s infinite"}}/>En vivo</div>}
          />
          <table style={{width:"100%",borderCollapse:"collapse"}}>
            <thead><tr style={{borderBottom:"1px solid var(--border-subtle)"}}>
              {["Canal","Sesiones","Vol. en vivo","Tendencia"].map(h=><th key={h} style={{padding:"6px 8px",textAlign:"left",fontSize:11,color:"var(--text-4)",fontWeight:500,letterSpacing:0.8,textTransform:"uppercase"}}>{h}</th>)}
            </tr></thead>
            <tbody>
              {DEMO_CHANNELS.map((ch,i)=>(
                <tr key={ch.id} style={{borderBottom:"1px solid var(--surface-row)",opacity:tblReady?1:0,transform:tblReady?"none":"translateX(-16px)",transition:`opacity 0.4s ease ${i*70}ms,transform 0.4s ease ${i*70}ms`}}>
                  <td style={{padding:"11px 8px"}}><ChannelChip name={ch.name} color={ch.color}/></td>
                  <td style={{padding:"11px 8px"}}><span style={{fontSize:18,fontWeight:700,color:"var(--text-1)"}}>{ch.pct}%</span> <span style={{fontSize:10,color:"var(--text-3)"}}>({ch.sessions})</span></td>
                  <td style={{padding:"11px 8px"}}><span style={{fontSize:12,fontWeight:600,color:ch.delta>=0?"#10B981":"#EF4444"}}>{ch.delta>=0?"+":""}{ch.delta}%</span></td>
                  <td style={{padding:"11px 8px",width:160}}>
                    <div style={{display:"flex",alignItems:"center",gap:8}}>
                      <div style={{flex:1,height:6,background:"var(--surface-alt2)",borderRadius:3,overflow:"hidden"}}>
                        <div style={{height:"100%",borderRadius:3,background:`linear-gradient(90deg,${ch.color}88,${ch.color})`,width:tblReady?`${ch.bar}%`:"0%",transition:`width 1s cubic-bezier(0.4,0,0.2,1) ${i*80+400}ms`,boxShadow:`0 0 7px ${ch.color}50`}}/>
                      </div>
                      <span style={{fontSize:10,color:"var(--text-3)",width:28}}>{ch.bar}%</span>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
        <Card delay={380} pad="18px 20px">
          <SH title="Estado de integraciones" sub="APIs · canales externos"/>
          <div style={{display:"flex",flexDirection:"column",gap:8}}>
            {DEMO_INTEGRATIONS.map((it,i)=>(
              <div key={i} style={{display:"flex",alignItems:"center",gap:10,padding:"10px 12px",background:"var(--surface-alt)",border:"1px solid var(--border-subtle)",borderRadius:9,animation:`fadeInUp 0.4s ease ${i*70+200}ms both`}}>
                <div style={{width:32,height:32,borderRadius:8,background:"var(--accent-bg)",border:"1px solid var(--border)",display:"flex",alignItems:"center",justifyContent:"center",fontSize:14,color:"var(--accent)",flexShrink:0}}>{it.icon}</div>
                <div style={{flex:1}}>
                  <div style={{fontSize:11,fontWeight:500,color:"var(--text-1)"}}>{it.name}</div>
                  <div style={{fontSize:9,color:"var(--text-4)",marginTop:1}}>{it.calls} hoy · {it.lat}ms</div>
                </div>
                <StatusDot st={it.st}/>
              </div>
            ))}
          </div>
        </Card>
      </div>
      {/* Journey + Hourly chart */}
      <div style={{display:"grid",gridTemplateColumns:"1fr 460px",gap:14}}>
        <Card delay={440} pad="18px 20px">
          <SH title="Últimos viajes de cliente (timeline)" sub="Recorridos omnicanal · en vivo"
            right={<div style={{display:"flex",alignItems:"center",gap:5}}><div style={{width:6,height:6,borderRadius:"50%",background:"#10B981",animation:"pulse 1.5s infinite"}}/><span style={{fontSize:9,color:"#10B981"}}>En vivo</span></div>}
          />
          {DEMO_JOURNEYS.map((j,i)=>{
            const statusCfg:{[k:string]:{bg:string;color:string}}={
              Completado:{bg:"rgba(16,185,129,0.14)",color:"#10B981"},
              Activo:    {bg:"rgba(249,115,22,0.14)", color:"#F97316"},
              Procesado: {bg:"rgba(251,191,36,0.14)", color:"#D97706"},
            };
            const sc=statusCfg[j.status]??statusCfg.Procesado;
            return (
              <div key={i} style={{display:"flex",alignItems:"center",gap:14,padding:"13px 0",borderBottom:i<DEMO_JOURNEYS.length-1?"1px solid var(--surface-row)":"none",opacity:journeyVis?1:0,transform:journeyVis?"none":"translateX(-18px)",transition:`opacity 0.4s ease ${i*70}ms,transform 0.4s ease ${i*70}ms`}}>

                {/* Avatar con figura humana según género */}
                <div style={{width:44,height:44,borderRadius:14,background:`${j.color}16`,border:`1.5px solid ${j.color}38`,display:"flex",alignItems:"center",justifyContent:"center",flexShrink:0,position:"relative"}}>
                  {j.gender==="f" ? (
                    <svg width="26" height="26" viewBox="0 0 24 28" fill={j.color} aria-hidden="true">
                      {/* Cabello largo */}
                      <path d="M6,8 Q4,14 5,22" stroke={j.color} strokeWidth="2.8" fill="none" strokeLinecap="round" opacity="0.65"/>
                      <path d="M18,8 Q20,14 19,22" stroke={j.color} strokeWidth="2.8" fill="none" strokeLinecap="round" opacity="0.65"/>
                      <path d="M7,3 Q7,-1 12,-1 Q17,-1 17,3" fill={j.color} opacity="0.75"/>
                      {/* Cabeza */}
                      <circle cx="12" cy="7" r="5.5"/>
                      {/* Cuello */}
                      <rect x="10.5" y="12" width="3" height="2.5" opacity="0.7"/>
                      {/* Vestido */}
                      <path d="M9,14 L5,27 L19,27 L15,14 Z" opacity="0.85"/>
                    </svg>
                  ) : (
                    <svg width="26" height="26" viewBox="0 0 24 28" fill={j.color} aria-hidden="true">
                      {/* Cabeza */}
                      <circle cx="12" cy="6.5" r="5.5"/>
                      {/* Cabello corto */}
                      <path d="M6.5,4 Q7,0 12,0 Q17,0 17.5,4" fill={j.color} opacity="0.5"/>
                      {/* Cuello */}
                      <rect x="10.5" y="11.5" width="3" height="2" opacity="0.7"/>
                      {/* Cuerpo/camisa */}
                      <path d="M7,14 L6,22 L10,22 L10,27 L14,27 L14,22 L18,22 L17,14 Q14.5,12.5 12,12.5 Q9.5,12.5 7,14Z" opacity="0.85"/>
                      {/* Brazos */}
                      <path d="M7,14 L4,20" stroke={j.color} strokeWidth="2.5" strokeLinecap="round" fill="none"/>
                      <path d="M17,14 L20,20" stroke={j.color} strokeWidth="2.5" strokeLinecap="round" fill="none"/>
                    </svg>
                  )}
                </div>

                {/* Nombre */}
                <div style={{width:72,flexShrink:0}}>
                  <span style={{fontSize:13,fontWeight:600,color:"var(--text-1)"}}>{j.name}</span>
                </div>

                {/* Pasos del journey */}
                <div style={{flex:1,display:"flex",alignItems:"center",overflow:"hidden",gap:0}}>
                  {j.path.map((step,si)=>{
                    const isLast=si===j.path.length-1;
                    return (
                      <div key={si} style={{display:"flex",alignItems:"center"}}>
                        {si>0&&(
                          <div style={{position:"relative",width:20,height:12,flexShrink:0,display:"flex",alignItems:"center"}}>
                            <div style={{width:"100%",height:2,background:`linear-gradient(90deg,${j.color}30,${j.color}${isLast?"80":"30"})`,borderRadius:1}}/>
                            <div style={{position:"absolute",right:0,width:5,height:5,borderTop:`2px solid ${j.color}${isLast?"80":"40"}`,borderRight:`2px solid ${j.color}${isLast?"80":"40"}`,transform:"rotate(45deg) translate(-1px,-1px)"}}/>
                          </div>
                        )}
                        <div style={{padding:"4px 10px",borderRadius:6,
                          background:isLast?`${j.color}18`:"var(--surface-alt)",
                          border:`1px solid ${isLast?j.color+"40":"var(--border-subtle)"}`,
                          display:"flex",alignItems:"center",gap:4,flexShrink:0,
                          boxShadow:isLast?`0 0 8px ${j.color}20`:"none",
                        }}>
                          <div style={{width:5,height:5,borderRadius:"50%",background:isLast?j.color:"var(--text-4)",flexShrink:0,boxShadow:isLast?`0 0 4px ${j.color}`:"none"}}/>
                          <span style={{fontSize:11,color:isLast?j.color:"var(--text-3)",whiteSpace:"nowrap",fontWeight:isLast?600:400}}>{step}</span>
                        </div>
                      </div>
                    );
                  })}
                </div>

                {/* Badge de estado */}
                <span style={{padding:"4px 12px",borderRadius:20,background:sc.bg,color:sc.color,fontSize:11,fontWeight:600,flexShrink:0,letterSpacing:0.2}}>{j.status}</span>
              </div>
            );
          })}
        </Card>
        <Card delay={500} pad="18px 20px">
          <SH title="Volumen por canal · hora" sub="Hoy — todos los canales" right={<span style={{fontSize:9,color:"var(--text-4)"}}>ahora: {nowHour}h</span>}/>
          <div style={{display:"flex",gap:12,flexWrap:"wrap",marginBottom:10}}>
            {SERIES.map(s=><div key={s.label} style={{display:"flex",alignItems:"center",gap:5}}><div style={{width:20,height:2,background:s.color,boxShadow:`0 0 4px ${s.color}`}}/><span style={{fontSize:9,color:"var(--text-2)"}}>{s.label}</span></div>)}
          </div>
          <svg width="100%" viewBox={`0 0 ${W} ${H+22}`} style={{overflow:"visible"}} onMouseLeave={()=>setTip(null)}>
            <defs>
              {SERIES.map(s=><linearGradient key={s.label} id={`hg${s.color.slice(1)}`} x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor={s.color} stopOpacity="0.2"/><stop offset="100%" stopColor={s.color} stopOpacity="0"/></linearGradient>)}
              <clipPath id="hC"><rect x="0" y="0" height={H} width={chartReady?W:0} style={{transition:"width 1.6s cubic-bezier(0.4,0,0.2,1)"}}/></clipPath>
            </defs>
            {[0,0.5,1].map((t,i)=>{const y=12+(1-t)*(H-24);return(<g key={i}><line x1={20} y1={y} x2={W-20} y2={y} stroke="var(--border-subtle)" strokeWidth="1"/><text x={16} y={y+3} textAnchor="end" fontSize="8" fill="var(--text-4)">{Math.round(t*48)}</text></g>);})}
            {[0,4,8,12,16,20,24].map(h=><text key={h} x={20+(h/24)*(W-40)} y={H+16} textAnchor="middle" fontSize="8" fill="var(--text-4)">{h}h</text>)}
            {nowHour>0&&<line x1={20+(Math.min(nowHour,24)/24)*(W-40)} y1={12} x2={20+(Math.min(nowHour,24)/24)*(W-40)} y2={H-12} stroke="var(--accent)" strokeOpacity="0.3" strokeWidth="1" strokeDasharray="3 3"/>}
            <g clipPath="url(#hC)">
              {SERIES.map((s,si)=><path key={s.label} d={paths[si].area} fill={`url(#hg${s.color.slice(1)})`}/>)}
              {SERIES.map((s,si)=><path key={s.label} d={paths[si].line} fill="none" stroke={s.color} strokeWidth="1.8" strokeLinejoin="round"/>)}
            </g>
            {WA_H.map((_,hi)=>{const x=20+(hi/24)*(W-40);return(<rect key={hi} x={x-9} y={0} width={18} height={H} fill="transparent" style={{cursor:"crosshair"}} onMouseEnter={()=>setTip({x,h:hi})}/>);})}
            {tip&&(()=>{const vals=SERIES.map(s=>({label:s.label,v:s.data[tip.h]??0,color:s.color}));const tw=112,th=14+vals.length*16;const tx=tip.x+tw+20>W?tip.x-tw-8:tip.x+8;return(<g><line x1={tip.x} y1={12} x2={tip.x} y2={H-12} stroke="var(--accent)" strokeOpacity="0.4" strokeWidth="1" strokeDasharray="3 3"/><rect x={tx} y={10} width={tw} height={th} rx="6" fill="var(--surface-nav)" stroke="var(--border)" strokeWidth="1"/><text x={tx+8} y={22} fontSize="9" fill="var(--text-3)">{tip.h}:00h</text>{vals.map((v,vi)=>(<g key={vi}><circle cx={tx+12} cy={30+vi*16} r="3" fill={v.color}/><text x={tx+20} y={34+vi*16} fontSize="9" fill="var(--text-1)">{v.label}</text><text x={tx+tw-8} y={34+vi*16} fontSize="9" fill="var(--text-1)" fontWeight="600" textAnchor="end">{v.v}</text></g>))}</g>);})()}
          </svg>
        </Card>
      </div>
      {/* Mapa de calor Colombia + días pico */}
      <div style={{display:"grid",gridTemplateColumns:"1fr 1fr",gap:14,marginTop:14}}>
        <TopCiudades/>
        <PeakDaysChart/>
      </div>
    </div>
  );
}

/* ══════════════════════════════════════════════════════════════════════════
   VIEW 1 · CANALES INTEGRADOS
══════════════════════════════════════════════════════════════════════════ */
function ViewCanales() {
  const { data: rawChannels, loading } = useChannels();
  const realChs = rawChannels ? extractList<ChannelItem>(rawChannels as { results?: ChannelItem[] } | ChannelItem[]) : [];
  const hasReal = realChs.length > 0;
  const ICONS:{[k:string]:string} = {whatsapp:"💬",web:"🌐",widget:"🌐",messenger:"📱",email:"✉️"};
  const [configCh,setConfigCh]=useState<string|null>(null);
  const [cfgName,setCfgName]=useState(""); const [cfgWh,setCfgWh]=useState("https://");
  const [cfgActive,setCfgActive]=useState(true); const [cfgNotif,setCfgNotif]=useState(true);
  const [cfgSaved,setCfgSaved]=useState(false);
  function openConfig(name:string,active:boolean){setCfgName(name);setCfgActive(active);setCfgWh("https://");setCfgSaved(false);setConfigCh(name);}
  function saveConfig(){setCfgSaved(true);setTimeout(()=>setCfgSaved(false),2000);}

  const ConfigPanel = configCh ? (
    <SlideOver title={`Configurar · ${configCh}`} sub="Ajustes del canal de comunicación" onClose={()=>setConfigCh(null)}>
      <FormRow label="Nombre del canal"><FormInput value={cfgName} onChange={setCfgName} placeholder="Nombre visible"/></FormRow>
      <FormRow label="Webhook URL entrante"><FormInput value={cfgWh} onChange={setCfgWh} placeholder="https://api.ejemplo.com/webhook"/></FormRow>
      <FormRow label="Estado y notificaciones">
        <FormToggle label="Canal activo" desc="Recibe y envía mensajes" value={cfgActive} onChange={setCfgActive}/>
        <FormToggle label="Notificaciones" desc="Alertas cuando hay fallas" value={cfgNotif} onChange={setCfgNotif}/>
      </FormRow>
      <FormRow label="Token de autenticación"><FormInput value="" onChange={()=>{}} placeholder="wst_••••••••••••••" type="password"/></FormRow>
      <div style={{display:"flex",gap:10,marginTop:8}}>
        <button onClick={saveConfig} style={{flex:1,padding:"10px",borderRadius:8,border:"none",background:"var(--accent)",color:"#0b1120",fontWeight:700,fontSize:12,cursor:"pointer",fontFamily:"inherit"}}>{cfgSaved?"✓ Guardado":"Guardar cambios"}</button>
        <button onClick={()=>setConfigCh(null)} style={{padding:"10px 16px",borderRadius:8,border:"1px solid var(--border)",background:"none",color:"var(--text-3)",fontSize:12,cursor:"pointer",fontFamily:"inherit"}}>Cancelar</button>
      </div>
    </SlideOver>
  ) : null;

  return (
    <div style={{padding:"20px 24px 32px"}}>
      {ConfigPanel}
      <PageTitle title="Canales Integrados" sub={hasReal?"Canales reales del backend":"Gestión y rendimiento de cada canal de comunicación"}/>
      {loading && <Spinner/>}
      {!loading && hasReal && (
        <div style={{display:"grid",gridTemplateColumns:"repeat(3,1fr)",gap:16,marginBottom:20}}>
          {realChs.map((ch,i)=>(
            <Card key={ch.id} delay={i*80} pad="22px 24px">
              <div style={{display:"flex",alignItems:"center",justifyContent:"space-between",marginBottom:18}}>
                <div style={{display:"flex",alignItems:"center",gap:12}}>
                  <div style={{width:42,height:42,borderRadius:12,background:"var(--accent-bg)",border:"1px solid var(--border)",display:"flex",alignItems:"center",justifyContent:"center",fontSize:20}}>{ICONS[ch.kind]??"📡"}</div>
                  <div>
                    <div style={{fontSize:14,fontWeight:700,color:"var(--text-1)"}}>{ch.name}</div>
                    <StatusDot st={ch.is_active?"healthy":"error"}/>
                  </div>
                </div>
                <div style={{textAlign:"right"}}><div style={{fontSize:11,color:"var(--text-3)"}}>{ch.kind}</div></div>
              </div>
              <div style={{display:"flex",justifyContent:"flex-end",marginTop:12}}>
                <button onClick={()=>openConfig(ch.name,ch.is_active)} style={{fontSize:10,padding:"4px 12px",borderRadius:6,background:"var(--accent-bg)",border:"1px solid var(--border)",color:"var(--accent)",cursor:"pointer",fontFamily:"inherit"}}>Configurar →</button>
              </div>
            </Card>
          ))}
        </div>
      )}
      {!loading && !hasReal && (
        <div style={{display:"grid",gridTemplateColumns:"1fr 1fr",gap:16,marginBottom:20}}>
          {DEMO_CHANNELS.map((ch,i)=>(
            <Card key={ch.id} delay={i*80} pad="22px 24px">
              <div style={{display:"flex",alignItems:"center",justifyContent:"space-between",marginBottom:18}}>
                <div style={{display:"flex",alignItems:"center",gap:12}}>
                  <div style={{width:42,height:42,borderRadius:12,background:`${ch.color}18`,border:`1px solid ${ch.color}30`,display:"flex",alignItems:"center",justifyContent:"center",fontSize:20}}>{ch.id==="wa"?"💬":ch.id==="web"?"🌐":ch.id==="msg"?"📱":"✉️"}</div>
                  <div><div style={{fontSize:14,fontWeight:700,color:"var(--text-1)"}}>{ch.name}</div><StatusDot st={ch.status}/></div>
                </div>
                <div style={{textAlign:"right"}}>
                  <div style={{fontSize:22,fontWeight:700,color:ch.color}}>{ch.pct}%</div>
                  <div style={{fontSize:9,color:"var(--text-4)"}}>del total</div>
                </div>
              </div>
              <div style={{display:"grid",gridTemplateColumns:"1fr 1fr 1fr",gap:12,marginBottom:16}}>
                {[{label:"Sesiones",value:ch.sessions},{label:"Msg. entradas",value:ch.msgs_in.toLocaleString()},{label:"Msg. salidas",value:ch.msgs_out.toLocaleString()}].map(m=>(
                  <div key={m.label} style={{textAlign:"center",padding:"10px 8px",background:"var(--surface-alt)",borderRadius:8,border:"1px solid var(--border-subtle)"}}>
                    <div style={{fontSize:16,fontWeight:700,color:"var(--text-1)"}}>{m.value}</div>
                    <div style={{fontSize:9,color:"var(--text-4)",marginTop:2}}>{m.label}</div>
                  </div>
                ))}
              </div>
              <div style={{marginBottom:8}}>
                <div style={{display:"flex",justifyContent:"space-between",marginBottom:5}}>
                  <span style={{fontSize:10,color:"var(--text-2)"}}>T. respuesta prom.</span>
                  <span style={{fontSize:11,fontWeight:600,color:"var(--text-1)"}}>{ch.avg_resp}</span>
                </div>
                <Bar value={ch.bar} color={ch.color} delay={i*80}/>
              </div>
              <div style={{display:"flex",justifyContent:"space-between",alignItems:"center",marginTop:12}}>
                <span style={{fontSize:10,color:ch.delta>=0?"#10B981":"#EF4444",fontWeight:600}}>{ch.delta>=0?"▲":"▼"} {Math.abs(ch.delta)}% vs ayer</span>
                <button onClick={()=>openConfig(ch.name,ch.status==="healthy")} style={{fontSize:10,padding:"4px 12px",borderRadius:6,background:"var(--accent-bg)",border:"1px solid var(--border)",color:"var(--accent)",cursor:"pointer",fontFamily:"inherit"}}>Configurar →</button>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

/* ══════════════════════════════════════════════════════════════════════════
   VIEW 2 · CLIENTES (CDP)
══════════════════════════════════════════════════════════════════════════ */
function ViewClientes() {
  const total=useCounter(14820,1100,100);
  const activos=useCounter(1247,1100,180);
  const nuevos=useCounter(83,1100,250);
  const [ready,setReady]=useState(false);
  useEffect(()=>{const t=setTimeout(()=>setReady(true),300);return()=>clearTimeout(t);},[]);
  const segments=[
    {label:"VIP",value:12,color:"#F59E0B",count:1778},{label:"Recurrentes",value:45,color:"#22D3EE",count:6669},
    {label:"Nuevos",value:30,color:"#10B981",count:4446},{label:"En riesgo",value:13,color:"#EF4444",count:1927},
  ];
  return (
    <div style={{padding:"20px 24px 32px"}}>
      <PageTitle title="Clientes · CDP 360°" sub="Perfil unificado de clientes y segmentación"/>
      <div style={{display:"grid",gridTemplateColumns:"repeat(4,1fr)",gap:12,marginBottom:20}}>
        {[{label:"Total clientes",value:total.toLocaleString(),color:"var(--accent)"},{label:"Activos hoy",value:activos.toLocaleString(),color:"#10B981"},{label:"Nuevos hoy",value:nuevos,color:"#F59E0B"},{label:"Recurrentes",value:"68%",color:"#8B5CF6"}].map((k,i)=>(
          <Card key={i} delay={i*70} pad="18px 20px">
            <div style={{fontSize:11,color:"var(--text-3)",letterSpacing:1,textTransform:"uppercase",marginBottom:8}}>{k.label}</div>
            <div style={{fontSize:28,fontWeight:700,color:k.color,letterSpacing:-0.8}}>{k.value}</div>
          </Card>
        ))}
      </div>
      <div style={{display:"grid",gridTemplateColumns:"300px 1fr",gap:16}}>
        <Card delay={300} pad="20px 22px">
          <SH title="Segmentos de clientes"/>
          {segments.map((s,i)=>(
            <div key={i} style={{marginBottom:16}}>
              <div style={{display:"flex",justifyContent:"space-between",marginBottom:5}}>
                <div style={{display:"flex",alignItems:"center",gap:7}}>
                  <div style={{width:8,height:8,borderRadius:2,background:s.color}}/>
                  <span style={{fontSize:11,color:"var(--text-2)"}}>{s.label}</span>
                </div>
                <div style={{textAlign:"right"}}>
                  <span style={{fontSize:12,fontWeight:700,color:"var(--text-1)"}}>{s.value}%</span>
                  <span style={{fontSize:9,color:"var(--text-4)",marginLeft:6}}>{s.count.toLocaleString()}</span>
                </div>
              </div>
              <Bar value={s.value} color={s.color} delay={i*80+300}/>
            </div>
          ))}
        </Card>
        <Card delay={360} pad="18px 0">
          <div style={{padding:"0 22px 14px"}}><SH title="Clientes recientes" sub="Últimas interacciones registradas"/></div>
          <table style={{width:"100%",borderCollapse:"collapse"}}>
            <thead><tr style={{borderBottom:"1px solid var(--border-subtle)"}}>
              {["Cliente","Segmento","Conversaciones","Canal","Último contacto"].map(h=><th key={h} style={{padding:"7px 14px",textAlign:"left",fontSize:9,color:"var(--text-4)",fontWeight:500,letterSpacing:0.8,textTransform:"uppercase"}}>{h}</th>)}
            </tr></thead>
            <tbody>
              {DEMO_CLIENTES.map((c,i)=>{
                const segC:{[k:string]:string}={VIP:"#F59E0B",Recurrente:"#22D3EE",Nuevo:"#10B981","En riesgo":"#EF4444"};
                return(
                  <tr key={i} style={{borderBottom:"1px solid var(--surface-row)",opacity:ready?1:0,transform:ready?"none":"translateX(-12px)",transition:`opacity 0.4s ease ${i*60}ms,transform 0.4s ease ${i*60}ms`}}>
                    <td style={{padding:"12px 14px"}}><div style={{fontSize:12,fontWeight:500,color:"var(--text-1)"}}>{c.name}</div></td>
                    <td style={{padding:"12px 14px"}}><span style={{fontSize:10,fontWeight:600,padding:"2px 8px",borderRadius:20,background:`${segC[c.segment]??'#64748B'}18`,color:segC[c.segment]??'#64748B'}}>{c.segment}</span></td>
                    <td style={{padding:"12px 14px",fontSize:12,fontWeight:600,color:"var(--text-1)"}}>{c.convs}</td>
                    <td style={{padding:"12px 14px"}}><ChannelChip name={c.canal} color={DEMO_CHANNELS.find(ch=>ch.name===c.canal)?.color??"#64748B"}/></td>
                    <td style={{padding:"12px 14px",fontSize:11,color:"var(--text-3)"}}>{c.ultimo}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Card>
      </div>
    </div>
  );
}

/* ══════════════════════════════════════════════════════════════════════════
   VIEW 3 · CONVERSACIONES — Chat en tiempo real + datos reales del backend
══════════════════════════════════════════════════════════════════════════ */

const BACKEND_BASE = process.env.NEXT_PUBLIC_BACKEND_API ?? "http://localhost:8000";
const WS_BASE = BACKEND_BASE.replace(/^http/, "ws");

const CONV_STATUS_COL: Record<string,string> = {
  bot:"#10B981",human:"#10B981",open:"#10B981",assigned:"#0E7490",
  queued:"#FBBF24",resolved:"#64748B",closed:"#64748B",
};
const CONV_STATUS_LBL: Record<string,string> = {
  bot:"Bot activo",human:"Con agente",open:"Abierta",assigned:"Asignada",
  queued:"En espera",resolved:"Resuelta",closed:"Cerrada",
};

function ViewConversaciones() {
  /* ── datos reales del backend ── */
  const { data: convRaw, loading: convLoading } = useConversations();
  const convList: ConvItem[] = Array.isArray(convRaw) ? convRaw : [];

  const [selId, setSelId] = useState<number | null>(null);
  const [filterStatus, setFilterStatus] = useState("todas");
  const [inputMsg, setInputMsg] = useState("");
  const [wsReady, setWsReady] = useState(false);

  const { msgs: rawMsgs, loading: msgsLoading } = useMessages(selId);
  const msgsEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(()=>{ msgsEndRef.current?.scrollIntoView({behavior:"smooth"}); },[rawMsgs, selId]);

  /* WebSocket del agente para tiempo real */
  useEffect(()=>{
    const tokens = getTokens();
    if (!tokens?.access) return;
    const ws = new WebSocket(`${WS_BASE}/ws/agent/?token=${tokens.access}`);
    wsRef.current = ws;
    ws.onopen  = ()=>setWsReady(true);
    ws.onclose = ()=>{ setWsReady(false); wsRef.current=null; };
    ws.onerror = ()=>setWsReady(false);
    return ()=>{ ws.close(); };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  /* Suscribir al WebSocket cuando cambia la conversación seleccionada */
  useEffect(()=>{
    if (!selId || !wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) return;
    wsRef.current.send(JSON.stringify({type:"conversation.subscribe", conversation_id:selId}));
    return ()=>{
      if (wsRef.current?.readyState === WebSocket.OPEN)
        wsRef.current.send(JSON.stringify({type:"conversation.unsubscribe"}));
    };
  }, [selId, wsReady]);

  const selConv  = convList.find(c=>c.id===selId)??null;
  const selColor = chanColor(selConv?.channel);
  const selAvatar= selConv?.customer?.name ? initials(selConv.customer.name) : "?";
  const selStatus= selConv?.status ?? "open";

  const FILTERS = [
    {key:"todas",   label:"Todas"},
    {key:"bot",     label:"Bot activo"},
    {key:"queued",  label:"En espera"},
    {key:"human",   label:"Con agente"},
    {key:"resolved",label:"Resueltas"},
  ];
  const filtered     = filterStatus==="todas" ? convList : convList.filter(c=>c.status===filterStatus);
  const activeCount  = convList.filter(c=>!["resolved","closed"].includes(c.status)).length;
  const waitingCount = convList.filter(c=>c.status==="queued").length;

  function handleSend() {
    const text = inputMsg.trim();
    if (!text || !selId) return;
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({type:"message.send", conversation_id:selId, body:text, client_msg_id:`c${Date.now()}`}));
      setInputMsg("");
      inputRef.current?.focus();
    }
  }

  return (
    <div style={{display:"flex",height:"100%",overflow:"hidden"}}>

      {/* ═══ COL 1: CONVERSACIONES ═══ */}
      <div style={{width:272,flexShrink:0,borderRight:"1px solid var(--border)",display:"flex",flexDirection:"column",overflow:"hidden",background:"var(--surface)"}}>
        <div style={{padding:"14px 14px 10px",borderBottom:"1px solid var(--border)"}}>
          <div style={{display:"flex",justifyContent:"space-between",alignItems:"center",marginBottom:10}}>
            <div style={{fontSize:13,fontWeight:700,color:"var(--text-1)",letterSpacing:0.3}}>
              {convLoading ? "Cargando…" : `${convList.length} conversación${convList.length!==1?"es":""}`}
            </div>
            <div title={wsReady?"WebSocket activo":"Sin conexión WS"} style={{width:8,height:8,borderRadius:"50%",background:wsReady?"#10B981":"#94A3B8",boxShadow:wsReady?"0 0 6px #10B981":"none"}}/>
          </div>
          <div style={{display:"flex",gap:3,flexWrap:"wrap"}}>
            {FILTERS.map(f=>(
              <button key={f.key} onClick={()=>setFilterStatus(f.key)} style={{
                fontSize:9,padding:"2px 8px",borderRadius:20,border:"none",cursor:"pointer",fontFamily:"inherit",
                background:filterStatus===f.key?"var(--accent)":"var(--surface-alt2)",
                color:filterStatus===f.key?"var(--surface-nav)":"var(--text-3)",
                fontWeight:filterStatus===f.key?700:400,transition:"all 0.15s",
              }}>{f.label}</button>
            ))}
          </div>
        </div>

        <div style={{flex:1,overflowY:"auto"}}>
          {convLoading ? (
            <div style={{padding:24,textAlign:"center",color:"var(--text-4)",fontSize:12}}>Cargando…</div>
          ) : filtered.length===0 ? (
            <div style={{padding:24,textAlign:"center",color:"var(--text-4)",fontSize:12}}>
              <div style={{fontSize:28,marginBottom:8,opacity:0.4}}>💬</div>
              {filterStatus==="todas" ? "Sin conversaciones aún" : "Sin conversaciones con este filtro"}
            </div>
          ) : filtered.map(c=>{
            const isSel = c.id===selId;
            const col   = chanColor(c.channel);
            const sc    = CONV_STATUS_COL[c.status]??"#64748B";
            const av    = c.customer?.name ? initials(c.customer.name) : "?";
            return (
              <button key={c.id} onClick={()=>setSelId(c.id)} style={{
                display:"block",width:"100%",padding:"11px 13px",border:"none",cursor:"pointer",textAlign:"left",
                fontFamily:"inherit",
                background:isSel?"var(--accent-bg)":"transparent",
                borderLeft:isSel?"3px solid var(--accent)":"3px solid transparent",
                borderBottom:"1px solid var(--border-subtle)",
                transition:"all 0.15s",
              }}>
                <div style={{display:"flex",gap:9,alignItems:"flex-start"}}>
                  <div style={{position:"relative",flexShrink:0}}>
                    <div style={{width:36,height:36,borderRadius:"50%",background:`${col}22`,border:`2px solid ${col}`,display:"flex",alignItems:"center",justifyContent:"center",fontSize:11,fontWeight:700,color:col}}>{av}</div>
                    <div style={{position:"absolute",bottom:0,right:0,width:9,height:9,borderRadius:"50%",background:sc,border:"2px solid var(--surface)"}}/>
                  </div>
                  <div style={{flex:1,minWidth:0}}>
                    <div style={{display:"flex",justifyContent:"space-between",alignItems:"center"}}>
                      <div style={{fontSize:12,fontWeight:600,color:"var(--text-1)",whiteSpace:"nowrap",overflow:"hidden",textOverflow:"ellipsis",maxWidth:120}}>{c.customer?.name??"Cliente"}</div>
                      <span style={{fontSize:9,color:"var(--text-4)",flexShrink:0}}>{elapsed(c.last_message_at)}</span>
                    </div>
                    <div style={{display:"flex",alignItems:"center",gap:5,marginTop:2}}>
                      <span style={{fontSize:8,padding:"1px 5px",borderRadius:3,background:`${col}20`,color:col,fontWeight:700,textTransform:"uppercase",flexShrink:0}}>{chanLabel(c.channel).replace(" Widget","")}</span>
                      <span style={{fontSize:10,color:sc,overflow:"hidden",whiteSpace:"nowrap",textOverflow:"ellipsis",flex:1}}>{CONV_STATUS_LBL[c.status]??c.status}</span>
                    </div>
                  </div>
                </div>
              </button>
            );
          })}
        </div>

        <div style={{padding:"9px 13px",borderTop:"1px solid var(--border)",display:"flex",justifyContent:"space-around",background:"var(--surface-alt)"}}>
          {[
            {val:activeCount,  label:"activas", col:"var(--accent)"},
            {val:waitingCount, label:"en espera",col:"#FBBF24"},
            {val:convList.length,label:"total",  col:"var(--text-3)"},
          ].map(s=>(
            <div key={s.label} style={{textAlign:"center"}}>
              <div style={{fontSize:16,fontWeight:800,color:s.col}}>{s.val}</div>
              <div style={{fontSize:8,color:"var(--text-4)",textTransform:"uppercase",letterSpacing:0.3}}>{s.label}</div>
            </div>
          ))}
        </div>
      </div>

      {/* ═══ COL 2: CHAT ═══ */}
      <div style={{flex:1,display:"flex",flexDirection:"column",overflow:"hidden",minWidth:0}}>
        {selConv ? <>
          <div style={{padding:"11px 18px",borderBottom:"1px solid var(--border)",display:"flex",justifyContent:"space-between",alignItems:"center",flexShrink:0,background:"var(--surface)"}}>
            <div style={{display:"flex",alignItems:"center",gap:10}}>
              <div style={{position:"relative"}}>
                <div style={{width:34,height:34,borderRadius:"50%",background:`${selColor}22`,border:`2px solid ${selColor}`,display:"flex",alignItems:"center",justifyContent:"center",fontSize:11,fontWeight:700,color:selColor}}>{selAvatar}</div>
                <div style={{position:"absolute",bottom:0,right:0,width:9,height:9,borderRadius:"50%",background:CONV_STATUS_COL[selStatus]??"#64748B",border:"2px solid var(--surface)"}}/>
              </div>
              <div>
                <div style={{fontSize:14,fontWeight:700,color:"var(--text-1)"}}>{selConv.customer?.name??"Cliente"}</div>
                <div style={{display:"flex",alignItems:"center",gap:7,marginTop:1}}>
                  <ChannelChip name={chanLabel(selConv.channel)} color={selColor}/>
                  <span style={{fontSize:10,color:CONV_STATUS_COL[selStatus]??"#64748B"}}>{CONV_STATUS_LBL[selStatus]??selStatus}</span>
                </div>
              </div>
            </div>
            <div style={{display:"flex",alignItems:"center",gap:8}}>
              <span style={{fontSize:10,color:"var(--text-4)",padding:"4px 10px",borderRadius:6,background:"var(--surface-alt)",border:"1px solid var(--border-subtle)"}}>Conv #{selConv.id}</span>
            </div>
          </div>

          <div style={{flex:1,overflowY:"auto",padding:"16px 20px",display:"flex",flexDirection:"column",gap:10}}>
            <div style={{display:"flex",alignItems:"center",gap:8,margin:"4px 0"}}>
              <div style={{flex:1,height:1,background:"var(--border-subtle)"}}/>
              <span style={{fontSize:9,color:"var(--text-4)",padding:"2px 8px",borderRadius:10,background:"var(--surface-alt)"}}>Hoy</span>
              <div style={{flex:1,height:1,background:"var(--border-subtle)"}}/>
            </div>

            {msgsLoading && rawMsgs.length===0 && (
              <div style={{textAlign:"center",color:"var(--text-4)",fontSize:12,padding:20}}>Cargando mensajes…</div>
            )}

            {rawMsgs.map((m: MessageItem)=>{
              const isAgent  = m.sender_type==="agent";
              const isBot    = m.sender_type==="bot";
              const isSystem = m.sender_type==="system";
              if (isSystem) return (
                <div key={m.id} style={{textAlign:"center",fontSize:9,color:"var(--text-4)",padding:"2px 0"}}>{m.body}</div>
              );
              const col  = isAgent?"var(--accent)":isBot?"#8B5CF6":selColor;
              const name = isAgent?(m.agent_name??"Agente"):isBot?"Bot IA":(selConv.customer?.name??"Cliente");
              const tStr = new Date(m.created_at).toLocaleTimeString("es-CO",{hour:"2-digit",minute:"2-digit"});
              return (
                <div key={m.id} style={{display:"flex",flexDirection:"column",alignItems:isAgent?"flex-end":"flex-start",gap:3,animation:"fadeInUp 0.25s ease both"}}>
                  <div style={{fontSize:9,color:"var(--text-4)",display:"flex",alignItems:"center",gap:5,flexDirection:isAgent?"row-reverse":"row"}}>
                    <div style={{width:16,height:16,borderRadius:"50%",background:`${col}25`,border:`1px solid ${col}50`,display:"flex",alignItems:"center",justifyContent:"center",fontSize:8,color:col,fontWeight:700}}>{isAgent?"A":isBot?"🤖":selAvatar[0]}</div>
                    <span style={{color:col,fontWeight:600}}>{name}</span>
                    <span>{tStr}</span>
                  </div>
                  <div style={{
                    maxWidth:"68%",padding:"9px 13px",borderRadius:12,
                    borderBottomRightRadius:isAgent?2:12,borderBottomLeftRadius:isAgent?12:2,
                    background:isAgent?"var(--accent)":isBot?"#8B5CF610":"var(--surface-alt2)",
                    border:isAgent?"none":`1px solid ${col}25`,
                    fontSize:12,color:isAgent?"var(--surface-nav)":"var(--text-1)",lineHeight:1.6,
                    wordBreak:"break-word",boxShadow:isAgent?"0 2px 10px var(--accent)35":"none",
                  }}>{m.body}</div>
                </div>
              );
            })}
            <div ref={msgsEndRef}/>
          </div>

          <div style={{padding:"12px 18px",borderTop:"1px solid var(--border)",flexShrink:0,background:"var(--surface)"}}>
            <div style={{display:"flex",gap:8,alignItems:"flex-end"}}>
              <input
                ref={inputRef}
                value={inputMsg}
                onChange={e=>setInputMsg(e.target.value)}
                onKeyDown={e=>{if(e.key==="Enter"&&!e.shiftKey){e.preventDefault();handleSend();}}}
                placeholder={wsReady?`Responder a ${selConv.customer?.name??"cliente"}… (Enter)`:"Conectando WebSocket…"}
                disabled={!wsReady}
                style={{
                  flex:1,padding:"11px 14px",borderRadius:10,
                  background:"var(--surface-alt2)",border:"1px solid var(--border)",
                  color:"var(--text-1)",fontSize:13,fontFamily:"inherit",
                  outline:"none",transition:"border-color 0.15s",opacity:wsReady?1:0.5,
                }}
                onFocus={e=>(e.target.style.borderColor="var(--accent)")}
                onBlur={e=>(e.target.style.borderColor="var(--border)")}
              />
              <button onClick={handleSend} disabled={!inputMsg.trim()||!wsReady} style={{
                padding:"11px 18px",borderRadius:10,background:"var(--accent)",border:"none",cursor:"pointer",
                color:"var(--surface-nav)",display:"flex",alignItems:"center",gap:6,fontSize:12,fontWeight:600,fontFamily:"inherit",
                opacity:inputMsg.trim()&&wsReady?1:0.4,transition:"all 0.15s",
                boxShadow:inputMsg.trim()&&wsReady?"0 2px 12px var(--accent)40":"none",
              }}>{IC.send} Enviar</button>
            </div>
            <div style={{fontSize:9,color:"var(--text-4)",marginTop:5,display:"flex",alignItems:"center",gap:6}}>
              <div style={{width:5,height:5,borderRadius:"50%",background:wsReady?"#10B981":"#EF4444",animation:"pulse 2s infinite"}}/>
              {wsReady?"En línea · tiempo real":"Sin WS — inicia sesión para enviar"}
              {" · "}{rawMsgs.length} mensajes
            </div>
          </div>
        </> : (
          <div style={{flex:1,display:"flex",alignItems:"center",justifyContent:"center",flexDirection:"column",gap:12,padding:24,textAlign:"center"}}>
            <div style={{fontSize:40,opacity:0.3}}>💬</div>
            <div style={{fontSize:14,fontWeight:600,color:"var(--text-3)"}}>
              {convLoading?"Cargando conversaciones…":convList.length===0?"Sin conversaciones aún":"Selecciona una conversación"}
            </div>
            {!convLoading&&convList.length===0&&(
              <div style={{fontSize:11,color:"var(--text-4)",maxWidth:280}}>
                Las conversaciones del chat widget aparecerán aquí en tiempo real cuando los clientes escriban al soporte.
              </div>
            )}
          </div>
        )}
      </div>

      {/* ═══ COL 3: FICHA ═══ */}
      {selConv&&(
        <div style={{width:248,flexShrink:0,borderLeft:"1px solid var(--border)",display:"flex",flexDirection:"column",overflow:"hidden",background:"var(--surface)"}}>
          <div style={{padding:"18px 14px 14px",borderBottom:"1px solid var(--border)",textAlign:"center",background:"var(--surface-alt)"}}>
            <div style={{width:48,height:48,borderRadius:"50%",background:`${selColor}22`,border:`2px solid ${selColor}`,display:"flex",alignItems:"center",justifyContent:"center",fontSize:15,fontWeight:700,color:selColor,margin:"0 auto 10px"}}>{selAvatar}</div>
            <div style={{fontSize:14,fontWeight:700,color:"var(--text-1)"}}>{selConv.customer?.name??"Cliente"}</div>
            <div style={{fontSize:11,color:"var(--text-3)",marginTop:2}}>{selConv.customer?.email??"—"}</div>
            <div style={{display:"flex",justifyContent:"center",gap:6,marginTop:8}}>
              <span style={{fontSize:10,fontWeight:600,padding:"3px 10px",borderRadius:20,background:`${CONV_STATUS_COL[selStatus]??"#64748B"}20`,color:CONV_STATUS_COL[selStatus]??"#64748B"}}>{CONV_STATUS_LBL[selStatus]??selStatus}</span>
            </div>
          </div>

          <div style={{flex:1,overflowY:"auto",padding:"12px 14px",display:"flex",flexDirection:"column",gap:9}}>
            <div style={{fontSize:9,color:"var(--text-4)",textTransform:"uppercase",letterSpacing:0.6,fontWeight:700,marginBottom:2}}>Información</div>
            {[
              {icon:"🌐",label:"Canal",         val:chanLabel(selConv.channel)},
              {icon:"🤖",label:"Atendido por",  val:selConv.assigned_agent?selConv.assigned_agent.name:"Bot IA"},
              {icon:"⏱",label:"Iniciada",       val:elapsed(selConv.created_at)},
              {icon:"🔁",label:"Último mensaje", val:elapsed(selConv.last_message_at)},
              {icon:"🆔",label:"Conv ID",        val:`#${selConv.id}`},
            ].map(row=>(
              <div key={row.label} style={{display:"flex",gap:8,alignItems:"flex-start",padding:"7px 9px",borderRadius:8,background:"var(--surface-alt)",border:"1px solid var(--border-subtle)"}}>
                <div style={{fontSize:13,flexShrink:0,width:18,textAlign:"center"}}>{row.icon}</div>
                <div style={{minWidth:0}}>
                  <div style={{fontSize:8,color:"var(--text-4)",textTransform:"uppercase",letterSpacing:0.4,marginBottom:1}}>{row.label}</div>
                  <div style={{fontSize:11,color:"var(--text-1)",fontWeight:500,wordBreak:"break-all"}}>{row.val}</div>
                </div>
              </div>
            ))}
          </div>

          <div style={{padding:"10px 12px",borderTop:"1px solid var(--border)",display:"flex",flexDirection:"column",gap:5}}>
            <div style={{fontSize:9,color:"var(--text-4)",textTransform:"uppercase",letterSpacing:0.5,marginBottom:2}}>Acciones</div>
            {([
              {label:"Asignar a mí",          col:"var(--accent)", action:()=>{
                wsRef.current?.send(JSON.stringify({type:"conversation.accept",conversation_id:selId}));
              }},
              {label:"Marcar como resuelto",   col:"#10B981", action:()=>{
                if(!confirm("¿Marcar esta conversación como resuelta?")) return;
                wsRef.current?.send(JSON.stringify({type:"conversation.resolve",conversation_id:selId}));
              }},
              {label:"Ver historial completo", col:"#8B5CF6", action:()=>{
                window.open(`${BACKEND_BASE}/api/conversations/${selId}/`,"_blank");
              }},
            ] as {label:string;col:string;action:()=>void}[]).map(a=>(
              <button key={a.label} onClick={()=>a.action()} style={{
                padding:"7px 10px",borderRadius:7,border:`1px solid ${a.col}30`,
                background:`${a.col}10`,color:a.col,cursor:"pointer",fontFamily:"inherit",
                fontSize:10,fontWeight:600,textAlign:"left",transition:"background 0.15s",
              }}
              onMouseEnter={e=>(e.currentTarget.style.background=`${a.col}22`)}
              onMouseLeave={e=>(e.currentTarget.style.background=`${a.col}10`)}>
                {a.label}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

/* ══════════════════════════════════════════════════════════════════════════
   VIEW 4 · BOT & IA
══════════════════════════════════════════════════════════════════════════ */
function ViewBot() {
  const cont=useCounter(68,1100,100);
  const [ready,setReady]=useState(false);
  useEffect(()=>{const t=setTimeout(()=>setReady(true),300);return()=>clearTimeout(t);},[]);
  return (
    <div style={{padding:"20px 24px 32px"}}>
      <PageTitle title="Bot & IA" sub="Orquestación predictiva · rendimiento del motor de IA"/>
      <div style={{display:"grid",gridTemplateColumns:"repeat(3,1fr)",gap:14,marginBottom:20}}>
        {[
          {label:"Resolución autónoma IA",value:`${cont}%`,color:"#10B981",gauge:cont},
          {label:"Siguiente Mejor Acción",value:"Activa",color:"var(--accent)",sub:"NBA en tiempo real"},
          {label:"Alertas cuello botella",value:"2",color:"#F59E0B",sub:"Messenger · alta latencia"},
        ].map((m,i)=>(
          <Card key={i} delay={i*80} pad="20px 22px">
            <div style={{fontSize:9,color:"var(--text-3)",letterSpacing:1,textTransform:"uppercase",marginBottom:10}}>{m.label}</div>
            <div style={{display:"flex",alignItems:"center",justifyContent:"space-between"}}>
              <div>
                <div style={{fontSize:28,fontWeight:700,color:m.color,letterSpacing:-0.8}}>{m.value}</div>
                {m.sub&&<div style={{fontSize:10,color:"var(--text-4)",marginTop:4}}>{m.sub}</div>}
              </div>
              {m.gauge!=null&&<Gauge value={m.gauge} color={m.color}/>}
            </div>
          </Card>
        ))}
      </div>
      <div style={{display:"grid",gridTemplateColumns:"1fr 340px",gap:16}}>
        <Card delay={300} pad="18px 0">
          <div style={{padding:"0 22px 14px"}}><SH title="Top intenciones manejadas" sub="Volumen hoy · tasa de resolución bot"/></div>
          <table style={{width:"100%",borderCollapse:"collapse"}}>
            <thead><tr style={{borderBottom:"1px solid var(--border-subtle)"}}>
              {["Intención","Conversaciones","Resueltas por bot","Efectividad"].map(h=><th key={h} style={{padding:"7px 14px",textAlign:"left",fontSize:9,color:"var(--text-4)",fontWeight:500,letterSpacing:0.8,textTransform:"uppercase"}}>{h}</th>)}
            </tr></thead>
            <tbody>
              {DEMO_INTENTS.map((it,i)=>(
                <tr key={i} style={{borderBottom:"1px solid var(--surface-row)",opacity:ready?1:0,transition:`opacity 0.4s ease ${i*60}ms`}}>
                  <td style={{padding:"12px 14px"}}>
                    <div style={{display:"flex",alignItems:"center",gap:8}}>
                      <div style={{width:8,height:8,borderRadius:2,background:it.color,boxShadow:`0 0 5px ${it.color}`}}/>
                      <span style={{fontSize:11,color:"var(--text-1)"}}>{it.intent}</span>
                    </div>
                  </td>
                  <td style={{padding:"12px 14px",fontSize:12,fontWeight:600,color:"var(--text-1)"}}>{it.count}</td>
                  <td style={{padding:"12px 14px",fontSize:12,color:"var(--text-2)"}}>{Math.round(it.count*it.resolved/100)}</td>
                  <td style={{padding:"12px 14px",width:140}}>
                    <div style={{display:"flex",alignItems:"center",gap:8}}>
                      <div style={{flex:1,height:5,background:"var(--surface-alt2)",borderRadius:3,overflow:"hidden"}}>
                        <div style={{height:"100%",borderRadius:3,background:it.color,width:ready?`${it.resolved}%`:"0%",transition:`width 1s ease ${i*60+300}ms`}}/>
                      </div>
                      <span style={{fontSize:10,color:"var(--text-2)",width:28}}>{it.resolved}%</span>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
        <Card delay={380} pad="20px 22px">
          <SH title="Configuración bot" sub="Estado del motor IA"/>
          {[{label:"Contención",value:cont,color:"#10B981"},{label:"Éxito resolución",value:78,color:"var(--accent)"},{label:"Satisfacción",value:82,color:"#8B5CF6"},{label:"Turnos promedio",value:42,color:"#F59E0B"}].map((m,i)=>(
            <div key={i} style={{marginBottom:16}}>
              <div style={{display:"flex",justifyContent:"space-between",marginBottom:5}}>
                <span style={{fontSize:11,color:"var(--text-2)"}}>{m.label}</span>
                <span style={{fontSize:12,fontWeight:600,color:"var(--text-1)"}}>{m.value}{m.label==="Turnos promedio"?" turn":"%"}</span>
              </div>
              <Bar value={m.value} color={m.color} delay={i*80+300}/>
            </div>
          ))}
        </Card>
      </div>
    </div>
  );
}

/* ══════════════════════════════════════════════════════════════════════════
   VIEW 5 · AGENTES
══════════════════════════════════════════════════════════════════════════ */
function ViewAgentes() {
  const [ready,setReady]=useState(false);
  const { data: realAgents, loading } = useAgents();
  useEffect(()=>{setReady(false);const t=setTimeout(()=>setReady(true),200);return()=>clearTimeout(t);},[loading]);
  const SC:{[k:string]:string}={online:"#10B981",busy:"#F59E0B",away:"#64748B",offline:"#334155"};
  const isReal = !!(realAgents&&realAgents.length>0);

  return (
    <div style={{padding:"20px 24px 32px"}}>
      <PageTitle title="Agentes" sub={isReal?"Datos reales del backend · disponibilidad actual":"Rendimiento, disponibilidad y carga de trabajo"}/>
      {loading && <Spinner/>}
      {!loading && isReal && (
        <>
          <div style={{display:"grid",gridTemplateColumns:"repeat(5,1fr)",gap:12,marginBottom:20}}>
            {realAgents!.map((a,i)=>(
              <Card key={a.id} delay={i*70} pad="18px 20px" style={{textAlign:"center"}}>
                <div style={{width:48,height:48,borderRadius:14,background:"var(--accent-bg2)",border:"1px solid var(--border)",display:"flex",alignItems:"center",justifyContent:"center",fontSize:16,fontWeight:700,color:"var(--accent)",margin:"0 auto 12px"}}>{initials(a.name)}</div>
                <div style={{fontSize:12,fontWeight:600,color:"var(--text-1)",marginBottom:4}}>{a.name}</div>
                <div style={{display:"flex",alignItems:"center",justifyContent:"center",gap:5,marginBottom:12}}>
                  <div style={{width:7,height:7,borderRadius:"50%",background:SC[a.status]??"#64748B",boxShadow:`0 0 6px ${SC[a.status]??"#64748B"}`}}/>
                  <span style={{fontSize:9,color:SC[a.status]??"#64748B"}}>{a.status}</span>
                </div>
                <div style={{padding:"6px 4px",background:"var(--surface-alt)",borderRadius:7,fontSize:10,color:"var(--text-3)"}}>{a.level}</div>
              </Card>
            ))}
          </div>
          <Card delay={400} pad="18px 0">
            <div style={{padding:"0 22px 14px"}}><SH title="Agentes del sistema" sub="Lista actual · disponibilidad en tiempo real"/></div>
            <table style={{width:"100%",borderCollapse:"collapse"}}>
              <thead><tr style={{borderBottom:"1px solid var(--border-subtle)"}}>
                {["Agente","Nivel","Estado"].map(h=><th key={h} style={{padding:"7px 14px",textAlign:"left",fontSize:9,color:"var(--text-4)",fontWeight:500,letterSpacing:0.8,textTransform:"uppercase"}}>{h}</th>)}
              </tr></thead>
              <tbody>
                {realAgents!.map((a,i)=>(
                  <tr key={a.id} style={{borderBottom:"1px solid var(--surface-row)",opacity:ready?1:0,transition:`opacity 0.4s ease ${i*60}ms`}}>
                    <td style={{padding:"12px 14px"}}>
                      <div style={{display:"flex",alignItems:"center",gap:10}}>
                        <div style={{width:28,height:28,borderRadius:7,background:"var(--accent-bg)",border:"1px solid var(--border)",display:"flex",alignItems:"center",justifyContent:"center",fontSize:10,fontWeight:700,color:"var(--accent)"}}>{initials(a.name)}</div>
                        <span style={{fontSize:12,color:"var(--text-1)",fontWeight:500}}>{a.name}</span>
                      </div>
                    </td>
                    <td style={{padding:"12px 14px",fontSize:12,color:"var(--text-2)"}}>{a.level}</td>
                    <td style={{padding:"12px 14px"}}>
                      <div style={{display:"flex",alignItems:"center",gap:6}}>
                        <div style={{width:7,height:7,borderRadius:"50%",background:SC[a.status]??"#64748B",boxShadow:`0 0 5px ${SC[a.status]??"#64748B"}`}}/>
                        <span style={{fontSize:11,color:SC[a.status]??"#64748B"}}>{a.status}</span>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        </>
      )}
      {!loading && !isReal && (
        <>
          <div style={{display:"grid",gridTemplateColumns:"repeat(5,1fr)",gap:12,marginBottom:20}}>
            {DEMO_AGENTS.map((a,i)=>(
              <Card key={i} delay={i*70} pad="18px 20px" style={{textAlign:"center"}}>
                <div style={{width:48,height:48,borderRadius:14,background:"var(--accent-bg2)",border:"1px solid var(--border)",display:"flex",alignItems:"center",justifyContent:"center",fontSize:16,fontWeight:700,color:"var(--accent)",margin:"0 auto 12px"}}>{a.av}</div>
                <div style={{fontSize:12,fontWeight:600,color:"var(--text-1)",marginBottom:4}}>{a.name}</div>
                <div style={{display:"flex",alignItems:"center",justifyContent:"center",gap:5,marginBottom:12}}>
                  <div style={{width:7,height:7,borderRadius:"50%",background:SC[a.st],boxShadow:`0 0 6px ${SC[a.st]}`}}/>
                  <span style={{fontSize:9,color:SC[a.st]}}>{a.st}</span>
                </div>
                <div style={{display:"grid",gridTemplateColumns:"1fr 1fr",gap:8}}>
                  {[{l:"Casos",v:a.cases},{l:"CSAT",v:`★${a.csat}`}].map(m=>(
                    <div key={m.l} style={{padding:"6px 4px",background:"var(--surface-alt)",borderRadius:7}}>
                      <div style={{fontSize:13,fontWeight:700,color:"var(--text-1)"}}>{m.v}</div>
                      <div style={{fontSize:8,color:"var(--text-4)"}}>{m.l}</div>
                    </div>
                  ))}
                </div>
                <div style={{marginTop:12}}><Bar value={a.score} color={a.score>90?"#10B981":a.score>75?"var(--accent)":"#F59E0B"} delay={i*70+200}/></div>
              </Card>
            ))}
          </div>
          <Card delay={400} pad="18px 0">
            <div style={{padding:"0 22px 14px"}}><SH title="Tabla de rendimiento" sub="Demo · inicia backend para datos reales"/></div>
            <table style={{width:"100%",borderCollapse:"collapse"}}>
              <thead><tr style={{borderBottom:"1px solid var(--border-subtle)"}}>
                {["Agente","Casos","Resueltos","Bot %","CSAT","T. prom.","Cola","Score"].map(h=><th key={h} style={{padding:"7px 14px",textAlign:"left",fontSize:9,color:"var(--text-4)",fontWeight:500,letterSpacing:0.8,textTransform:"uppercase"}}>{h}</th>)}
              </tr></thead>
              <tbody>
                {DEMO_AGENTS.map((a,i)=>(
                  <tr key={i} style={{borderBottom:"1px solid var(--surface-row)",opacity:ready?1:0,transition:`opacity 0.4s ease ${i*60}ms`}}>
                    <td style={{padding:"12px 14px"}}>
                      <div style={{display:"flex",alignItems:"center",gap:10}}>
                        <div style={{width:28,height:28,borderRadius:7,background:"var(--accent-bg)",border:"1px solid var(--border)",display:"flex",alignItems:"center",justifyContent:"center",fontSize:10,fontWeight:700,color:"var(--accent)"}}>{a.av}</div>
                        <span style={{fontSize:12,color:"var(--text-1)",fontWeight:500}}>{a.name}</span>
                      </div>
                    </td>
                    <td style={{padding:"12px 14px",fontSize:13,fontWeight:600,color:"var(--text-1)"}}>{a.cases}</td>
                    <td style={{padding:"12px 14px",fontSize:12,color:"#10B981"}}>{a.resolved}</td>
                    <td style={{padding:"12px 14px",fontSize:12,color:"#8B5CF6"}}>{a.bot_rate}%</td>
                    <td style={{padding:"12px 14px",fontSize:12,color:"#F59E0B",fontWeight:600}}>★ {a.csat}</td>
                    <td style={{padding:"12px 14px",fontSize:11,color:"var(--text-2)"}}>{a.avg}</td>
                    <td style={{padding:"12px 14px",fontSize:12,color:a.q>5?"#EF4444":a.q>2?"#F59E0B":"#10B981",fontWeight:600}}>{a.q}</td>
                    <td style={{padding:"12px 14px",width:120}}>
                      <div style={{display:"flex",alignItems:"center",gap:7}}>
                        <div style={{flex:1,height:4,background:"var(--surface-alt2)",borderRadius:2,overflow:"hidden"}}>
                          <div style={{height:"100%",width:`${a.score}%`,borderRadius:2,background:a.score>90?"#10B981":a.score>75?"var(--accent)":"#F59E0B"}}/>
                        </div>
                        <span style={{fontSize:10,color:"var(--text-3)",width:24}}>{a.score}</span>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        </>
      )}
    </div>
  );
}

/* ══════════════════════════════════════════════════════════════════════════
   VIEW 6 · REPORTES
══════════════════════════════════════════════════════════════════════════ */
function ViewReportes() {
  const { data: stats } = useStats();
  const [downloading,setDownloading]=useState<string|null>(null);

  function handleCSV(title: string) {
    setDownloading(title);
    const now = new Date().toLocaleString("es-CO");
    const rows: string[][] = [
      ["Reporte Ihungo Channel", title],
      ["Generado el", now],
      [""],
      ["Métrica","Valor","vs Anterior"],
    ];
    if(title==="Resumen ejecutivo"){
      rows.push(
        ["Conversaciones hoy", String(stats?.today.opened??1247), "+12%"],
        ["Resueltas", String(stats?.today.resolved??893), "+8.7%"],
        ["CSAT promedio", stats?.today.csat_avg?stats.today.csat_avg.toFixed(1):"4.7", "+4.4%"],
        ["T. espera prom. (s)", String(stats?.today.avg_wait_seconds??134), "-18%"],
        ["Agentes online", String(stats?.agents_online??5), "+25%"],
      );
    } else if(title==="Rendimiento de agentes"){
      rows.push(["Agente","Casos","CSAT","T. Respuesta prom.","Score"]);
      DEMO_AGENTS.forEach(a=>rows.push([a.name,String(a.cases),String(a.csat),a.avg,String(a.score)+"%"]));
    } else if(title==="Canales integrados"){
      rows.push(["Canal","Sesiones","Msg. Entrada","Msg. Salida","T. Respuesta","Estado"]);
      DEMO_CHANNELS.forEach(c=>rows.push([c.name,String(c.sessions),String(c.msgs_in),String(c.msgs_out),c.avg_resp,c.status]));
    } else if(title==="Satisfacción (CSAT)"){
      rows.push(["Agente","CSAT","Casos resueltos"]);
      DEMO_AGENTS.forEach(a=>rows.push([a.name,String(a.csat),String(a.resolved)]));
    } else {
      rows.push(["No hay datos específicos disponibles","",""],["Use los filtros del sistema para más detalles","",""]);
    }
    downloadCSV(rows, `${title.replace(/\s+/g,"-").replace(/[&]/g,"y")}-${Date.now()}.csv`);
    setTimeout(()=>setDownloading(null),1200);
  }

  const reports=[
    {title:"Resumen ejecutivo",desc:"KPIs globales, tendencias y comparativa",icon:"📊",color:"var(--accent)"},
    {title:"Rendimiento de agentes",desc:"Métricas individuales y rankings",icon:"👥",color:"#10B981"},
    {title:"Bot & IA",desc:"Contención, intenciones, escalaciones",icon:"🤖",color:"#8B5CF6"},
    {title:"Canales integrados",desc:"Volumen, respuesta y tendencia por canal",icon:"📡",color:"#F59E0B"},
    {title:"Satisfacción (CSAT)",desc:"Puntuaciones, comentarios, evolución",icon:"⭐",color:"#F59E0B"},
    {title:"Integraciones & APIs",desc:"Uptime, latencias, errores por servicio",icon:"🔗",color:"#EF4444"},
  ];
  return (
    <div style={{padding:"20px 24px 32px"}}>
      <PageTitle title="Reportes & Analítica" sub="Informes prediseñados · exportación CSV / PDF"/>
      <div style={{display:"grid",gridTemplateColumns:"repeat(3,1fr)",gap:14,marginBottom:24}}>
        {reports.map((r,i)=>(
          <Card key={i} delay={i*70} pad="20px 22px" style={{cursor:"pointer"}}>
            <div style={{fontSize:28,marginBottom:12}}>{r.icon}</div>
            <div style={{fontSize:13,fontWeight:600,color:"var(--text-1)",marginBottom:6}}>{r.title}</div>
            <div style={{fontSize:11,color:"var(--text-3)",marginBottom:14}}>{r.desc}</div>
            <div style={{display:"flex",gap:8}}>
              <button style={{fontSize:10,padding:"4px 12px",borderRadius:6,background:"var(--accent-bg)",border:"1px solid var(--border)",color:"var(--accent)",cursor:"pointer",fontFamily:"inherit"}}>Ver reporte</button>
              <button onClick={()=>handleCSV(r.title)} style={{display:"flex",alignItems:"center",gap:5,fontSize:10,padding:"4px 12px",borderRadius:6,background:downloading===r.title?"var(--accent-bg)":"var(--surface-alt)",border:"1px solid var(--border-subtle)",color:downloading===r.title?"var(--accent)":"var(--text-3)",cursor:"pointer",fontFamily:"inherit"}}>{IC.download}{downloading===r.title?"Descargando…":"↓ CSV"}</button>
            </div>
          </Card>
        ))}
      </div>
      <Card delay={500} pad="20px 22px">
        <SH title="Resumen de periodo" sub={stats?"Datos reales · API conectada":"Diciembre 2026 · comparativa con noviembre"}/>
        <div style={{display:"grid",gridTemplateColumns:"repeat(5,1fr)",gap:16}}>
          {[
            {label:"Conversaciones",curr:stats?.today.opened?.toString()??"1,247",prev:"1,113",delta:"+12%",color:"var(--accent)"},
            {label:"Resueltas",curr:stats?.today.resolved?.toString()??"893",prev:"821",delta:"+8.7%",color:"#10B981"},
            {label:"CSAT prom.",curr:stats?.today.csat_avg?stats.today.csat_avg.toFixed(1):"4.7",prev:"4.5",delta:"+4.4%",color:"#F59E0B"},
            {label:"T. espera",curr:stats?.today.avg_wait_seconds!=null?fmtSeconds(stats.today.avg_wait_seconds):"2m 14s",prev:"2m 44s",delta:"-18%",color:"#10B981"},
            {label:"Agentes online",curr:stats?.agents_online?.toString()??"5",prev:"4",delta:"+25%",color:"#8B5CF6"},
          ].map((m,i)=>(
            <div key={i} style={{textAlign:"center",padding:"14px 10px",background:"var(--surface-alt)",borderRadius:10,border:"1px solid var(--border-subtle)"}}>
              <div style={{fontSize:9,color:"var(--text-4)",textTransform:"uppercase",letterSpacing:0.8,marginBottom:8}}>{m.label}</div>
              <div style={{fontSize:20,fontWeight:700,color:m.color,marginBottom:4}}>{m.curr}</div>
              <div style={{fontSize:9,color:"var(--text-4)"}}>vs {m.prev}</div>
              <div style={{fontSize:10,fontWeight:600,color:"#10B981",marginTop:4}}>{m.delta}</div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}

/* ══════════════════════════════════════════════════════════════════════════
   VIEW 7 · INTEGRACIONES
══════════════════════════════════════════════════════════════════════════ */
function ViewIntegraciones() {
  const { data: rawInts, loading } = useIntegrations();
  const realInts = rawInts ? extractList<IntegrationItem>(rawInts as { results?: IntegrationItem[] } | IntegrationItem[]) : [];
  const hasReal = realInts.length > 0;

  return (
    <div style={{padding:"20px 24px 32px"}}>
      <PageTitle title="Integraciones & APIs" sub={hasReal?"Integraciones reales del backend":"Estado detallado de canales externos y servicios conectados"}/>
      {loading && <Spinner/>}
      {!loading && hasReal && (
        <div style={{display:"grid",gridTemplateColumns:"1fr 1fr",gap:16}}>
          {realInts.map((it,i)=>(
            <Card key={it.id} delay={i*80} pad="22px 24px">
              <div style={{display:"flex",alignItems:"center",gap:14,marginBottom:18}}>
                <div style={{width:48,height:48,borderRadius:12,background:"var(--accent-bg)",border:"1px solid var(--border)",display:"flex",alignItems:"center",justifyContent:"center",fontSize:22,color:"var(--accent)"}}>📡</div>
                <div style={{flex:1}}>
                  <div style={{fontSize:14,fontWeight:700,color:"var(--text-1)"}}>{it.name}</div>
                  <StatusDot st={it.is_active?"healthy":"error"}/>
                </div>
              </div>
              <div style={{display:"flex",justifyContent:"flex-end",gap:8}}>
                <button style={{fontSize:10,padding:"4px 12px",borderRadius:6,background:"var(--accent-bg)",border:"1px solid var(--border)",color:"var(--accent)",cursor:"pointer",fontFamily:"inherit"}}>Ver logs</button>
                <button style={{fontSize:10,padding:"4px 12px",borderRadius:6,background:"var(--surface-alt)",border:"1px solid var(--border-subtle)",color:"var(--text-3)",cursor:"pointer",fontFamily:"inherit"}}>Configurar</button>
              </div>
            </Card>
          ))}
        </div>
      )}
      {!loading && !hasReal && (
        <div style={{display:"grid",gridTemplateColumns:"1fr 1fr",gap:16}}>
          {DEMO_INTEGRATIONS.map((it,i)=>(
            <Card key={i} delay={i*80} pad="22px 24px">
              <div style={{display:"flex",alignItems:"center",gap:14,marginBottom:18}}>
                <div style={{width:48,height:48,borderRadius:12,background:"var(--accent-bg)",border:"1px solid var(--border)",display:"flex",alignItems:"center",justifyContent:"center",fontSize:22,color:"var(--accent)"}}>{it.icon}</div>
                <div style={{flex:1}}>
                  <div style={{fontSize:14,fontWeight:700,color:"var(--text-1)"}}>{it.name}</div>
                  <StatusDot st={it.st}/>
                </div>
                <div style={{textAlign:"right"}}>
                  <div style={{fontSize:9,color:"var(--text-4)"}}>Plan</div>
                  <div style={{fontSize:11,fontWeight:600,color:"var(--accent)"}}>{it.plan}</div>
                </div>
              </div>
              <div style={{display:"grid",gridTemplateColumns:"1fr 1fr 1fr 1fr",gap:10,marginBottom:16}}>
                {[{l:"Uptime",v:`${it.up}%`,c:"#10B981"},{l:"Latencia",v:`${it.lat}ms`,c:"var(--accent)"},{l:"Llamadas",v:it.calls,c:"var(--text-1)"},{l:"Error %",v:it.errors,c:parseFloat(it.errors)>0.5?"#EF4444":"#10B981"}].map(m=>(
                  <div key={m.l} style={{textAlign:"center",padding:"8px 6px",background:"var(--surface-alt)",borderRadius:8,border:"1px solid var(--border-subtle)"}}>
                    <div style={{fontSize:14,fontWeight:700,color:m.c}}>{m.v}</div>
                    <div style={{fontSize:8,color:"var(--text-4)",marginTop:2}}>{m.l}</div>
                  </div>
                ))}
              </div>
              <Bar value={it.up} color={it.st==="healthy"?"#10B981":"#F59E0B"} delay={i*80+200}/>
              <div style={{display:"flex",justifyContent:"flex-end",marginTop:12,gap:8}}>
                <button style={{fontSize:10,padding:"4px 12px",borderRadius:6,background:"var(--accent-bg)",border:"1px solid var(--border)",color:"var(--accent)",cursor:"pointer",fontFamily:"inherit"}}>Ver logs</button>
                <button style={{fontSize:10,padding:"4px 12px",borderRadius:6,background:"var(--surface-alt)",border:"1px solid var(--border-subtle)",color:"var(--text-3)",cursor:"pointer",fontFamily:"inherit"}}>Configurar</button>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}

/* ══════════════════════════════════════════════════════════════════════════
   VIEW 9 · CONFIGURACIÓN — tabs reales con funcionalidad
══════════════════════════════════════════════════════════════════════════ */
function ViewConfig({setSel}:{setSel:(n:number)=>void}) {
  const [tab,setTab]=useState(0);
  /* General */
  const [wsName,setWsName]=useState("Ihungo Channel");
  const [tz,setTz]=useState("America/Bogota");
  const [autoAssign,setAutoAssign]=useState(true);
  const [csat,setCsat]=useState(true);
  const [maxSession,setMaxSession]=useState("30");
  /* Notificaciones */
  const [notifSound,setNotifSound]=useState(()=>typeof localStorage!=="undefined"&&localStorage.getItem("ih-notif-sound")!=="0");
  const [notifBell,setNotifBell]=useState(true);
  const [notifQueue,setNotifQueue]=useState(true);
  const [notifEmail,setNotifEmail]=useState(false);
  const [adminEmail,setAdminEmail]=useState("");
  /* Apariencia */
  const [compactMode,setCompactMode]=useState(false);
  const [animations,setAnimations]=useState(true);
  /* Bot */
  const [botOn,setBotOn]=useState(true);
  const [botThr,setBotThr]=useState("85");
  const [botTurns,setBotTurns]=useState("5");
  const [botEsc,setBotEsc]=useState(true);
  /* Privacidad */
  const [retention,setRetention]=useState("90");
  const [gdpr,setGdpr]=useState(false);
  const [audit,setAudit]=useState(true);
  /* Saved */
  const [saved,setSaved]=useState(false);

  function handleSave(){
    localStorage.setItem("ih-notif-sound",notifSound?"1":"0");
    setSaved(true); setTimeout(()=>setSaved(false),2200);
  }
  function testSound(){ setNotifSound(true); localStorage.setItem("ih-notif-sound","1"); playNotifSound(); }

  const navBtn=(label:string,idx:number)=>(
    <button onClick={()=>setSel(idx)} style={{display:"flex",alignItems:"center",gap:7,fontSize:11,padding:"7px 14px",borderRadius:8,background:"var(--accent-bg)",border:"1px solid var(--border)",color:"var(--accent)",cursor:"pointer",fontFamily:"inherit",fontWeight:600,marginTop:10}}>
      {label} →
    </button>
  );

  const TABS=[
    {label:"General",     icon:"⚙️"},
    {label:"Notificaciones",icon:"🔔"},
    {label:"Apariencia",  icon:"🎨"},
    {label:"Bot & IA",    icon:"🤖"},
    {label:"Canales",     icon:"📡"},
    {label:"Privacidad",  icon:"🔒"},
  ];
  const inp12:CSSProperties={width:"100%",padding:"9px 12px",borderRadius:8,border:"1px solid var(--border)",background:"var(--surface-alt)",color:"var(--text-1)",fontSize:12,fontFamily:"inherit",outline:"none"};

  return (
    <div style={{padding:"20px 24px 32px"}}>
      <PageTitle title="Configuración" sub="Parámetros del workspace · Ihungo Channel"/>
      <div style={{display:"grid",gridTemplateColumns:"190px 1fr",gap:20}}>
        {/* Tab sidebar */}
        <div style={{display:"flex",flexDirection:"column",gap:4}}>
          {TABS.map((t,i)=>(
            <button key={i} onClick={()=>setTab(i)} style={{
              display:"flex",alignItems:"center",gap:10,padding:"11px 14px",borderRadius:12,
              border:`1px solid ${tab===i?"var(--border-strong)":"var(--border)"}`,
              background:tab===i?"var(--accent-bg2)":"transparent",
              color:tab===i?"var(--accent)":"var(--text-3)",
              fontSize:12,fontWeight:tab===i?700:400,cursor:"pointer",fontFamily:"inherit",textAlign:"left",
              transition:"all 0.15s ease",boxShadow:tab===i?"var(--shadow)":"none",
            }}>
              <span style={{fontSize:16}}>{t.icon}</span>
              {t.label}
            </button>
          ))}
        </div>

        {/* Content panel */}
        <Card pad="24px 28px">
          {/* ── GENERAL ── */}
          {tab===0&&(
            <>
              <div style={{fontSize:15,fontWeight:700,color:"var(--text-1)",marginBottom:20}}>General</div>
              <FormRow label="Nombre del workspace">
                <input value={wsName} onChange={e=>setWsName(e.target.value)} style={inp12} placeholder="Ihungo Channel"/>
              </FormRow>
              <FormRow label="Zona horaria">
                <input value={tz} onChange={e=>setTz(e.target.value)} style={inp12} placeholder="America/Bogota"/>
              </FormRow>
              <FormRow label="Idioma del sistema">
                <input value="Español (Colombia)" readOnly style={{...inp12,opacity:0.7}}/>
              </FormRow>
              <FormToggle label="Auto-asignación de conversaciones" desc="Asigna al agente disponible más idóneo" value={autoAssign} onChange={setAutoAssign}/>
              <FormToggle label="CSAT automático al cerrar" desc="Encuesta de satisfacción tras resolver" value={csat} onChange={setCsat}/>
              <FormRow label="Duración máxima de sesión (min)">
                <input type="number" value={maxSession} onChange={e=>setMaxSession(e.target.value)} style={inp12}/>
              </FormRow>
              <div style={{marginTop:14,padding:"12px 16px",background:"var(--accent-bg)",borderRadius:10,border:"1px solid var(--border)",fontSize:11,color:"var(--text-2)"}}>
                💡 Accesos rápidos a otras secciones
              </div>
              {navBtn("Ir a Canales →",1)}
              {navBtn("Ir a Agentes →",5)}
            </>
          )}

          {/* ── NOTIFICACIONES ── */}
          {tab===1&&(
            <>
              <div style={{fontSize:15,fontWeight:700,color:"var(--text-1)",marginBottom:20}}>Notificaciones</div>
              <FormToggle label="Sonido al recibir mensajes" desc="Reproduce un tono corto cuando llega un mensaje" value={notifSound} onChange={v=>{setNotifSound(v);localStorage.setItem("ih-notif-sound",v?"1":"0");}}/>
              <div style={{paddingLeft:0,marginBottom:12}}>
                <button onClick={testSound} style={{fontSize:10,padding:"5px 14px",borderRadius:7,background:"var(--surface-alt2)",border:"1px solid var(--border)",color:"var(--text-2)",cursor:"pointer",fontFamily:"inherit"}}>🔊 Probar sonido</button>
              </div>
              <FormToggle label="Alertas de escritorio" desc="Notificaciones del navegador al recibir mensajes" value={notifBell} onChange={setNotifBell}/>
              <FormToggle label="Alerta de cola alta" desc="Avisar cuando hay más de 10 conversaciones en espera" value={notifQueue} onChange={setNotifQueue}/>
              <FormToggle label="Resúmenes por email" desc="Informe diario al administrador" value={notifEmail} onChange={setNotifEmail}/>
              {notifEmail&&(
                <FormRow label="Email del administrador">
                  <input type="email" value={adminEmail} onChange={e=>setAdminEmail(e.target.value)} style={inp12} placeholder="admin@empresa.com"/>
                </FormRow>
              )}
              {navBtn("Ir a Alertas →",6)}
            </>
          )}

          {/* ── APARIENCIA ── */}
          {tab===2&&(
            <>
              <div style={{fontSize:15,fontWeight:700,color:"var(--text-1)",marginBottom:20}}>Apariencia</div>
              <div style={{padding:"14px 16px",background:"var(--accent-bg)",border:"1px solid var(--border)",borderRadius:10,fontSize:11,color:"var(--text-2)",marginBottom:18}}>
                💡 El tema claro/oscuro se controla con el botón en el encabezado del panel.
              </div>
              <FormToggle label="Modo compacto" desc="Reduce el espacio entre elementos del panel" value={compactMode} onChange={setCompactMode}/>
              <FormToggle label="Animaciones y transiciones" desc="Efectos visuales al navegar entre secciones" value={animations} onChange={setAnimations}/>
              <FormRow label="Vista previa de estilo">
                <div style={{display:"flex",gap:8}}>
                  {["#0E7490","#7C3AED","#059669","#D97706","#DC2626"].map(c=>(
                    <div key={c} title={c} style={{width:28,height:28,borderRadius:"50%",background:c,cursor:"pointer",border:"2px solid transparent",boxShadow:"0 2px 8px rgba(0,0,0,0.15)"}}/>
                  ))}
                </div>
              </FormRow>
              {navBtn("Ir a Widget & Iframe →",8)}
            </>
          )}

          {/* ── BOT & IA ── */}
          {tab===3&&(
            <>
              <div style={{fontSize:15,fontWeight:700,color:"var(--text-1)",marginBottom:20}}>Bot & IA</div>
              <FormToggle label="Bot activado" desc="El bot responde automáticamente antes del agente" value={botOn} onChange={setBotOn}/>
              <FormRow label="Umbral de contención (%)">
                <input type="number" value={botThr} onChange={e=>setBotThr(e.target.value)} style={inp12} placeholder="85"/>
              </FormRow>
              <FormRow label="Turnos máximos del bot antes de escalar">
                <input type="number" value={botTurns} onChange={e=>setBotTurns(e.target.value)} style={inp12} placeholder="5"/>
              </FormRow>
              <FormToggle label="Escalación automática al agente" desc="Si el bot no resuelve en N turnos, escala" value={botEsc} onChange={setBotEsc}/>
              {navBtn("Ir a Bot & IA →",4)}
            </>
          )}

          {/* ── CANALES ── */}
          {tab===4&&(
            <>
              <div style={{fontSize:15,fontWeight:700,color:"var(--text-1)",marginBottom:20}}>Canales</div>
              <div style={{display:"flex",flexDirection:"column",gap:10}}>
                {[
                  {name:"WhatsApp Business", st:"healthy", msgs:"1,842", icon:"💬"},
                  {name:"Web Widget",        st:"healthy", msgs:"1,120", icon:"🌐"},
                  {name:"Meta Messenger",    st:"degraded",msgs:"694",   icon:"📱"},
                  {name:"Email / SMTP",      st:"healthy", msgs:"312",   icon:"✉️"},
                ].map((c,i)=>(
                  <div key={i} style={{display:"flex",alignItems:"center",gap:12,padding:"12px 14px",background:"var(--surface-alt)",borderRadius:12,border:"1px solid var(--border-subtle)"}}>
                    <span style={{fontSize:20,flexShrink:0}}>{c.icon}</span>
                    <div style={{flex:1}}>
                      <div style={{fontSize:12,fontWeight:600,color:"var(--text-1)"}}>{c.name}</div>
                      <StatusDot st={c.st}/>
                      <div style={{fontSize:10,color:"var(--text-4)",marginTop:1}}>{c.msgs} mensajes hoy</div>
                    </div>
                    <button onClick={()=>setSel(1)} style={{fontSize:10,padding:"5px 12px",borderRadius:8,background:"var(--accent-bg)",border:"1px solid var(--border)",color:"var(--accent)",cursor:"pointer",fontFamily:"inherit",fontWeight:600}}>Configurar →</button>
                  </div>
                ))}
              </div>
              {navBtn("Ver todos los canales →",1)}
            </>
          )}

          {/* ── PRIVACIDAD ── */}
          {tab===5&&(
            <>
              <div style={{fontSize:15,fontWeight:700,color:"var(--text-1)",marginBottom:20}}>Privacidad & Datos</div>
              <FormRow label="Retención de conversaciones (días)">
                <input type="number" value={retention} onChange={e=>setRetention(e.target.value)} style={inp12} placeholder="90"/>
              </FormRow>
              <FormToggle label="Anonimización GDPR" desc="Ocultar datos personales en exports y logs" value={gdpr} onChange={setGdpr}/>
              <FormToggle label="Log de auditoría activo" desc="Registrar todas las acciones de agentes" value={audit} onChange={setAudit}/>
              <div style={{marginTop:16,display:"flex",gap:8}}>
                <button style={{fontSize:11,padding:"8px 16px",borderRadius:9,background:"var(--surface-alt)",border:"1px solid var(--border-subtle)",color:"var(--text-3)",cursor:"pointer",fontFamily:"inherit"}}>📥 Exportar datos</button>
                <button style={{fontSize:11,padding:"8px 16px",borderRadius:9,background:"rgba(239,68,68,0.07)",border:"1px solid rgba(239,68,68,0.2)",color:"#EF4444",cursor:"pointer",fontFamily:"inherit"}}>🗑 Eliminar datos</button>
              </div>
            </>
          )}

          {/* Guardar */}
          <div style={{marginTop:28,display:"flex",justifyContent:"flex-end",gap:10}}>
            {saved&&<div style={{display:"flex",alignItems:"center",gap:6,fontSize:12,color:"#10B981",animation:"fadeInUp 0.3s ease"}}><span>✓</span> Configuración guardada</div>}
            <button onClick={handleSave} style={{padding:"10px 24px",borderRadius:10,border:"none",background:"var(--accent)",color:"#fff",fontSize:13,fontWeight:700,cursor:"pointer",fontFamily:"inherit",boxShadow:"0 4px 14px rgba(14,116,144,0.3)",transition:"opacity 0.2s"}}>
              Guardar cambios
            </button>
          </div>
        </Card>
      </div>
    </div>
  );
}

/* ══════════════════════════════════════════════════════════════════════════
   VIEW 8 · WIDGET & IFRAME
══════════════════════════════════════════════════════════════════════════ */
function ViewWidget() {
  const [color,setColor]=useState("#22D3EE");
  const [greeting,setGreeting]=useState("¡Hola! ¿En qué te podemos ayudar hoy?");
  const [chatTitle,setChatTitle]=useState("Soporte Ihungo");
  const [position,setPosition]=useState<"bottom-right"|"bottom-left">("bottom-right");
  const [botEnable,setBotEnable]=useState(true);
  const [copied,setCopied]=useState(false);

  const BACKEND = typeof window!=="undefined"?(process.env.NEXT_PUBLIC_BACKEND_API||"http://localhost:8000"):"http://localhost:8000";

  const embedScript=`<!-- Ihungo Channel Widget -->
<script>
  window.IhungoConfig = {
    apiUrl: "${BACKEND}",
    color: "${color}",
    greeting: "${greeting}",
    title: "${chatTitle}",
    position: "${position}",
    bot: ${botEnable}
  };
</script>
<script src="${BACKEND}/widget/embed.js" async></script>`;

  const iframeCode=`<iframe
  src="${BACKEND}/widget/?color=${encodeURIComponent(color)}&greeting=${encodeURIComponent(greeting)}&pos=${position}"
  style="position:fixed;${position==="bottom-right"?"right:20px":"left:20px"};bottom:20px;width:380px;height:600px;border:none;border-radius:16px;box-shadow:0 8px 32px rgba(0,0,0,0.3);z-index:9999"
  allow="microphone"
></iframe>`;

  function copyCode(code:string){navigator.clipboard?.writeText(code).catch(()=>{});setCopied(true);setTimeout(()=>setCopied(false),2000);}

  const inp12:CSSProperties={width:"100%",padding:"8px 12px",borderRadius:8,border:"1px solid var(--border)",background:"var(--surface-alt)",color:"var(--text-1)",fontSize:12,fontFamily:"inherit",outline:"none"};

  return (
    <div style={{padding:"20px 24px 32px"}}>
      <PageTitle title="Widget & Iframe" sub="Genera y personaliza el chat widget para incrustar en tu sitio web"/>
      <div style={{display:"grid",gridTemplateColumns:"340px 1fr",gap:20}}>

        {/* CONFIG */}
        <div style={{display:"flex",flexDirection:"column",gap:14}}>
          <Card pad="20px 22px" delay={0}>
            <SH title="Personalización"/>
            <div style={{marginBottom:14}}>
              <div style={{fontSize:10,fontWeight:700,color:"var(--text-4)",textTransform:"uppercase",letterSpacing:.8,marginBottom:6}}>TÍTULO DEL CHAT</div>
              <input value={chatTitle} onChange={e=>setChatTitle(e.target.value)} style={inp12} placeholder="Soporte Ihungo"/>
            </div>
            <div style={{marginBottom:14}}>
              <div style={{fontSize:10,fontWeight:700,color:"var(--text-4)",textTransform:"uppercase",letterSpacing:.8,marginBottom:6}}>MENSAJE DE BIENVENIDA</div>
              <textarea value={greeting} onChange={e=>setGreeting(e.target.value)} rows={2} style={{...inp12,resize:"none"}} placeholder="¡Hola! ¿En qué te ayudamos?"/>
            </div>
            <div style={{marginBottom:14}}>
              <div style={{fontSize:10,fontWeight:700,color:"var(--text-4)",textTransform:"uppercase",letterSpacing:.8,marginBottom:8}}>COLOR PRINCIPAL</div>
              <div style={{display:"flex",alignItems:"center",gap:10}}>
                <input type="color" value={color} onChange={e=>setColor(e.target.value)} style={{width:40,height:36,borderRadius:8,border:"1px solid var(--border)",cursor:"pointer",background:"none",padding:2}}/>
                <input value={color} onChange={e=>setColor(e.target.value)} style={{...inp12,flex:1}} placeholder="#22D3EE"/>
              </div>
            </div>
            <div style={{marginBottom:14}}>
              <div style={{fontSize:10,fontWeight:700,color:"var(--text-4)",textTransform:"uppercase",letterSpacing:.8,marginBottom:8}}>POSICIÓN</div>
              <div style={{display:"flex",gap:8}}>
                {(["bottom-right","bottom-left"] as const).map(p=>(
                  <button key={p} onClick={()=>setPosition(p)} style={{flex:1,padding:"8px 0",borderRadius:7,border:`1px solid ${position===p?"var(--accent)":"var(--border)"}`,background:position===p?"var(--accent-bg)":"none",color:position===p?"var(--accent)":"var(--text-3)",fontSize:10,cursor:"pointer",fontFamily:"inherit",fontWeight:position===p?600:400}}>{p==="bottom-right"?"↘ Derecha":"↙ Izquierda"}</button>
                ))}
              </div>
            </div>
            <FormToggle label="Bot IA activado" desc="Responde automáticamente antes del agente" value={botEnable} onChange={setBotEnable}/>
          </Card>
        </div>

        {/* PREVIEW + CODE */}
        <div style={{display:"flex",flexDirection:"column",gap:14}}>
          {/* Preview */}
          <Card pad="20px 22px" delay={80}>
            <SH title="Vista previa del widget"/>
            <div style={{position:"relative",height:220,background:"var(--surface-alt)",borderRadius:10,border:"1px solid var(--border-subtle)",overflow:"hidden",display:"flex",alignItems:"flex-end",justifyContent:position==="bottom-right"?"flex-end":"flex-start",padding:16}}>
              <div style={{background:"var(--surface-nav)",border:"1px solid var(--border)",borderRadius:16,width:220,boxShadow:"0 8px 32px rgba(0,0,0,0.3)"}}>
                <div style={{background:color,borderRadius:"16px 16px 0 0",padding:"12px 16px",display:"flex",alignItems:"center",gap:10}}>
                  <div style={{width:28,height:28,borderRadius:"50%",background:"rgba(255,255,255,0.2)",display:"flex",alignItems:"center",justifyContent:"center",fontSize:14}}>💬</div>
                  <div style={{flex:1}}><div style={{fontSize:12,fontWeight:700,color:"#fff"}}>{chatTitle||"Soporte"}</div><div style={{fontSize:9,color:"rgba(255,255,255,0.8)"}}>En línea</div></div>
                </div>
                <div style={{padding:"10px 12px"}}>
                  <div style={{background:color+"22",borderRadius:"12px 12px 12px 4px",padding:"8px 10px",fontSize:10,color:"var(--text-1)",marginBottom:8}}>{greeting.slice(0,60)}{greeting.length>60?"…":""}</div>
                  <div style={{display:"flex",gap:6,marginTop:8}}>
                    <input readOnly placeholder="Escribe aquí…" style={{flex:1,padding:"6px 10px",borderRadius:8,border:"1px solid var(--border)",background:"var(--surface-alt)",fontSize:10,color:"var(--text-3)"}}/>
                    <div style={{width:28,height:28,borderRadius:8,background:color,display:"flex",alignItems:"center",justifyContent:"center"}}>{IC.send}</div>
                  </div>
                </div>
              </div>
            </div>
          </Card>

          {/* Script embed */}
          <Card pad="20px 22px" delay={160}>
            <div style={{display:"flex",justifyContent:"space-between",alignItems:"center",marginBottom:14}}>
              <SH title="Código de integración (Script)"/>
              <button onClick={()=>copyCode(embedScript)} style={{display:"flex",alignItems:"center",gap:5,fontSize:10,padding:"4px 10px",borderRadius:6,background:copied?"var(--accent-bg)":"var(--surface-alt)",border:"1px solid var(--border)",color:copied?"var(--accent)":"var(--text-3)",cursor:"pointer",fontFamily:"inherit"}}>{IC.copy}{copied?"Copiado ✓":"Copiar"}</button>
            </div>
            <pre style={{fontSize:10,color:"var(--text-2)",background:"var(--surface-alt)",borderRadius:8,padding:"12px 14px",overflowX:"auto",border:"1px solid var(--border-subtle)",lineHeight:1.6,whiteSpace:"pre-wrap",wordBreak:"break-all"}}>{embedScript}</pre>
            <div style={{fontSize:10,color:"var(--text-4)",marginTop:8}}>Pega este código antes del cierre de {`</body>`} en tu sitio web.</div>
          </Card>

          {/* Iframe embed */}
          <Card pad="20px 22px" delay={240}>
            <div style={{display:"flex",justifyContent:"space-between",alignItems:"center",marginBottom:14}}>
              <SH title="Código iframe alternativo"/>
              <button onClick={()=>copyCode(iframeCode)} style={{display:"flex",alignItems:"center",gap:5,fontSize:10,padding:"4px 10px",borderRadius:6,background:"var(--surface-alt)",border:"1px solid var(--border)",color:"var(--text-3)",cursor:"pointer",fontFamily:"inherit"}}>{IC.copy}Copiar iframe</button>
            </div>
            <pre style={{fontSize:10,color:"var(--text-2)",background:"var(--surface-alt)",borderRadius:8,padding:"12px 14px",overflowX:"auto",border:"1px solid var(--border-subtle)",lineHeight:1.6,whiteSpace:"pre-wrap",wordBreak:"break-all"}}>{iframeCode}</pre>
            <div style={{fontSize:10,color:"var(--text-4)",marginTop:8}}>Usa este iframe si no puedes agregar scripts externos. Ajusta el estilo según tu sitio.</div>
          </Card>
        </div>
      </div>
    </div>
  );
}

/* ══════════════════════════════════════════════════════════════════════════
   VIEW ROUTER
══════════════════════════════════════════════════════════════════════════ */
function ViewRouter({sel,setSel}:{sel:number;setSel:(n:number)=>void}) {
  switch(sel) {
    case 0: return <ViewPanelGeneral/>;
    case 1: return <ViewCanales/>;
    case 2: return <ViewClientes/>;
    case 3: return <ViewConversaciones/>;
    case 4: return <ViewBot/>;
    case 5: return <ViewAgentes/>;
    case 6: return <ViewReportes/>;
    case 7: return <ViewIntegraciones/>;
    case 8: return <ViewWidget/>;
    case 9: return <ViewConfig setSel={setSel}/>;
    default: return <ViewPanelGeneral/>;
  }
}

/* ══════════════════════════════════════════════════════════════════════════
   MAIN PAGE
══════════════════════════════════════════════════════════════════════════ */
export default function Dashboard() {
  const [mounted,setMounted]=useState(false);
  const [sel,setSel]=useState(0);
  const [theme,setTheme]=useState<"dark"|"light">("light");
  const [authed,setAuthed]=useState(false);
  const prevOpened=useRef(0);
  useEffect(()=>{
    const saved = localStorage.getItem("ih-theme");
    if(saved==="light"||saved==="dark") setTheme(saved as "dark"|"light");
    setAuthed(!!getTokens());
    if(localStorage.getItem("ih-notif-sound")==null) localStorage.setItem("ih-notif-sound","1");
    setMounted(true);
  },[]);
  if(!mounted) return <div style={{minHeight:"100vh",background:"#F3F7FB"}} />;
  function toggleTheme(){
    setTheme(t=>{
      const next = t==="dark"?"light":"dark";
      localStorage.setItem("ih-theme",next);
      return next;
    });
  }

  return (
    <>
      {!authed&&<LoginModal onLogin={()=>setAuthed(true)}/>}
      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:ital,wght@0,300;0,400;0,500;0,600;0,700;0,800;1,400&display=swap');
        *,*::before,*::after{box-sizing:border-box;margin:0;padding:0;}

        /* ── LIGHT THEME — seguridad · amistad · compromiso (default) ── */
        [data-theme="light"]{
          --bg:#F3F7FB;
          --surface:rgba(255,255,255,0.97);
          --surface-nav:rgba(255,255,255,0.99);
          --surface-alt:rgba(14,116,144,0.045);
          --surface-alt2:rgba(14,116,144,0.08);
          --surface-row:rgba(0,0,0,0.018);
          --border:rgba(14,116,144,0.14);
          --border-strong:rgba(14,116,144,0.30);
          --border-subtle:rgba(0,0,0,0.065);
          --text-1:#0F172A;
          --text-2:#1E3A5F;
          --text-3:#4A5568;
          --text-4:#94A3B8;
          --accent:#0E7490;
          --accent-warm:#F97316;
          --accent-bg:rgba(14,116,144,0.08);
          --accent-bg2:rgba(14,116,144,0.14);
          --shadow:0 2px 16px rgba(14,116,144,0.07),0 1px 4px rgba(0,0,0,0.04);
          --dot-color:rgba(14,116,144,0.08);
          --glow-color:rgba(14,116,144,0.06);
        }

        /* ── DARK THEME — premium · nocturno ── */
        [data-theme="dark"]{
          --bg:#0A1628;
          --surface:rgba(16,24,42,0.80);
          --surface-nav:rgba(8,14,28,0.96);
          --surface-alt:rgba(255,255,255,0.03);
          --surface-alt2:rgba(255,255,255,0.055);
          --surface-row:rgba(255,255,255,0.025);
          --border:rgba(20,184,166,0.12);
          --border-strong:rgba(20,184,166,0.26);
          --border-subtle:rgba(255,255,255,0.055);
          --text-1:#F0F4F8;
          --text-2:#94A3B8;
          --text-3:#64748B;
          --text-4:#475569;
          --accent:#14B8A6;
          --accent-warm:#F97316;
          --accent-bg:rgba(20,184,166,0.10);
          --accent-bg2:rgba(20,184,166,0.18);
          --shadow:0 4px 24px rgba(0,0,0,0.32);
          --dot-color:rgba(20,184,166,0.055);
          --glow-color:rgba(20,184,166,0.05);
        }

        body{background:var(--bg,#F3F7FB);font-family:'Plus Jakarta Sans',system-ui,sans-serif;overflow-x:hidden;transition:background 0.35s ease;-webkit-font-smoothing:antialiased;}
        @keyframes fadeInUp{from{opacity:0;transform:translateY(14px);}to{opacity:1;transform:translateY(0);}}
        @keyframes pulse{0%,100%{opacity:1;transform:scale(1);}50%{opacity:0.5;transform:scale(1.4);}}
        @keyframes glowPulse{0%,100%{opacity:0.3;}50%{opacity:0.8;}}
        @keyframes spin{from{transform:rotate(0deg);}to{transform:rotate(360deg);}}
        @keyframes slideInRight{from{transform:translateX(100%);opacity:0;}to{transform:translateX(0);opacity:1;}}
        @keyframes notifBounce{0%{transform:scale(0.8);}60%{transform:scale(1.12);}100%{transform:scale(1);}}
        ::-webkit-scrollbar{width:4px;height:4px;}
        ::-webkit-scrollbar-track{background:transparent;}
        ::-webkit-scrollbar-thumb{background:var(--border-strong);border-radius:2px;}
        a,button,input,textarea{font-family:'Plus Jakarta Sans',system-ui,sans-serif;}
        input,textarea{outline:none;}
      `}</style>

      <div data-theme={theme} style={{height:"100vh",display:"flex",flexDirection:"column",background:"var(--bg)",color:"var(--text-1)",overflow:"hidden",position:"relative",transition:"background 0.3s ease,color 0.3s ease"}}>
        {/* Backgrounds */}
        <div style={{position:"fixed",inset:0,pointerEvents:"none",zIndex:0,backgroundImage:"radial-gradient(circle,var(--dot-color) 1px,transparent 1px)",backgroundSize:"32px 32px"}}/>
        <div style={{position:"fixed",top:-300,left:-200,width:700,height:700,borderRadius:"50%",background:`radial-gradient(circle,var(--glow-color) 0%,transparent 65%)`,pointerEvents:"none",zIndex:0,animation:"glowPulse 7s ease-in-out infinite"}}/>

        <div style={{position:"relative",zIndex:1,display:"flex",flexDirection:"column",height:"100%"}}>
          {/* HEADER */}
          <header style={{display:"flex",alignItems:"center",justifyContent:"space-between",padding:"0 28px",height:56,flexShrink:0,borderBottom:"1px solid var(--border)",background:"var(--surface-nav)",backdropFilter:"blur(20px)",transition:"background 0.3s ease,border-color 0.3s ease"}}>
            <div style={{display:"flex",alignItems:"center",gap:14}}>
              <IhungoLogo size={30}/>
              <div>
                <div style={{fontSize:15,fontWeight:700,color:"var(--text-1)",letterSpacing:-0.3}}>ihungo <span style={{color:"var(--accent)"}}>channel</span></div>
                <div style={{fontSize:11,color:"var(--text-4)",letterSpacing:1,textTransform:"uppercase"}}>Plataforma de soporte omnicanal</div>
              </div>
            </div>

            <div style={{textAlign:"center"}}>
              <div style={{fontSize:14,fontWeight:700,color:"var(--text-1)",letterSpacing:0.4}}>CENTRAL IHUNGO · {NAV[sel]?.label?.toUpperCase()}</div>
              <div style={{fontSize:12,color:"var(--text-4)"}}>Ecosistema de soporte y experiencia unificada</div>
            </div>

            <div style={{display:"flex",alignItems:"center",gap:12}}>
              <div style={{display:"flex",alignItems:"center",gap:7,padding:"5px 14px",borderRadius:24,background:"rgba(16,185,129,0.1)",border:"1px solid rgba(16,185,129,0.28)"}}>
                <div style={{width:7,height:7,borderRadius:"50%",background:"#10B981",boxShadow:"0 0 8px #10B981",animation:"pulse 2s infinite"}}/>
                <span style={{fontSize:12,fontWeight:700,color:"#10B981",letterSpacing:0.4}}>SISTEMA EN VIVO</span>
              </div>
              <div style={{display:"flex",alignItems:"center",gap:6,fontSize:13,color:"var(--text-3)"}}>
                <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>
                <Clock/>
              </div>
              {/* THEME TOGGLE */}
              <button onClick={toggleTheme} style={{
                display:"flex",alignItems:"center",gap:7,padding:"6px 14px",borderRadius:24,
                background:"var(--surface-alt2)",border:"1px solid var(--border)",
                color:"var(--text-2)",cursor:"pointer",fontSize:13,fontWeight:500,
                transition:"all 0.2s ease",
              }}>
                {theme==="dark"?IC.sun:IC.moon}
                {theme==="dark"?"Claro":"Oscuro"}
              </button>
            </div>
          </header>

          {/* BODY */}
          <div style={{display:"flex",flex:1,overflow:"hidden"}}>
            <Sidebar sel={sel} setSel={setSel}/>
            <main style={{flex:1,overflowY:sel===3?"hidden":"auto",display:"flex",flexDirection:"column"}}>
              <ViewRouter sel={sel} setSel={setSel}/>
            </main>
          </div>
        </div>
      </div>
    </>
  );
}
