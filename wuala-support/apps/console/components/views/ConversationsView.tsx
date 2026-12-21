"use client";

import { useEffect, useRef, useState } from "react";
import { getTokens } from "../../lib/api";
import { useConversations, useMessages, type ConvItem, type MessageItem } from "../../lib/hooks";
import { elapsed, chanLabel, chanColor, initials } from "../../lib/format";
import { BACKEND_BASE, WS_BASE } from "../../constants/env";
import { IC } from "../../constants/icons";
import { ChannelChip } from "../ui/ChannelChip";

const CONV_STATUS_COL: Record<string, string> = {
  bot: "#10B981", human: "#10B981", open: "#10B981", assigned: "#0E7490",
  queued: "#FBBF24", resolved: "#64748B", closed: "#64748B",
};
const CONV_STATUS_LBL: Record<string, string> = {
  bot: "Bot activo", human: "Con agente", open: "Abierta", assigned: "Asignada",
  queued: "En espera", resolved: "Resuelta", closed: "Cerrada",
};
const FILTERS = [
  { key: "todas",    label: "Todas" },
  { key: "bot",      label: "Bot activo" },
  { key: "queued",   label: "En espera" },
  { key: "human",    label: "Con agente" },
  { key: "resolved", label: "Resueltas" },
];

export function ConversationsView() {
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

  useEffect(() => { msgsEndRef.current?.scrollIntoView({ behavior: "smooth" }); }, [rawMsgs, selId]);

  useEffect(() => {
    const tokens = getTokens();
    if (!tokens?.access) return;
    const ws = new WebSocket(`${WS_BASE}/ws/agent/?token=${tokens.access}`);
    wsRef.current = ws;
    ws.onopen  = () => setWsReady(true);
    ws.onclose = () => { setWsReady(false); wsRef.current = null; };
    ws.onerror = () => setWsReady(false);
    return () => { ws.close(); };
  }, []);

  useEffect(() => {
    if (!selId || !wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) return;
    wsRef.current.send(JSON.stringify({ type: "conversation.subscribe", conversation_id: selId }));
    return () => {
      if (wsRef.current?.readyState === WebSocket.OPEN)
        wsRef.current.send(JSON.stringify({ type: "conversation.unsubscribe" }));
    };
  }, [selId, wsReady]);

  const selConv  = convList.find(c => c.id === selId) ?? null;
  const selColor = chanColor(selConv?.channel);
  const selAvatar = selConv?.customer?.name ? initials(selConv.customer.name) : "?";
  const selStatus = selConv?.status ?? "open";

  const filtered     = filterStatus === "todas" ? convList : convList.filter(c => c.status === filterStatus);
  const activeCount  = convList.filter(c => !["resolved", "closed"].includes(c.status)).length;
  const waitingCount = convList.filter(c => c.status === "queued").length;

  function handleSend() {
    const text = inputMsg.trim();
    if (!text || !selId) return;
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "message.send", conversation_id: selId, body: text, client_msg_id: `c${Date.now()}` }));
      setInputMsg("");
      inputRef.current?.focus();
    }
  }

  return (
    <div style={{ display: "flex", height: "100%", overflow: "hidden" }}>
      {/* COL 1: lista de conversaciones */}
      <div style={{ width: 272, flexShrink: 0, borderRight: "1px solid var(--border)", display: "flex", flexDirection: "column", overflow: "hidden", background: "var(--surface)" }}>
        <div style={{ padding: "14px 14px 10px", borderBottom: "1px solid var(--border)" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
            <div style={{ fontSize: 13, fontWeight: 700, color: "var(--text-1)", letterSpacing: 0.3 }}>
              {convLoading ? "Cargando…" : `${convList.length} conversación${convList.length !== 1 ? "es" : ""}`}
            </div>
            <div title={wsReady ? "WebSocket activo" : "Sin conexión WS"} style={{ width: 8, height: 8, borderRadius: "50%", background: wsReady ? "#10B981" : "#94A3B8", boxShadow: wsReady ? "0 0 6px #10B981" : "none" }} />
          </div>
          <div style={{ display: "flex", gap: 3, flexWrap: "wrap" }}>
            {FILTERS.map(f => (
              <button key={f.key} onClick={() => setFilterStatus(f.key)} style={{ fontSize: 9, padding: "2px 8px", borderRadius: 20, border: "none", cursor: "pointer", fontFamily: "inherit", background: filterStatus === f.key ? "var(--accent)" : "var(--surface-alt2)", color: filterStatus === f.key ? "var(--surface-nav)" : "var(--text-3)", fontWeight: filterStatus === f.key ? 700 : 400, transition: "all 0.15s" }}>{f.label}</button>
            ))}
          </div>
        </div>

        <div style={{ flex: 1, overflowY: "auto" }}>
          {convLoading ? (
            <div style={{ padding: 24, textAlign: "center", color: "var(--text-4)", fontSize: 12 }}>Cargando…</div>
          ) : filtered.length === 0 ? (
            <div style={{ padding: 24, textAlign: "center", color: "var(--text-4)", fontSize: 12 }}>
              <div style={{ fontSize: 28, marginBottom: 8, opacity: 0.4 }}>💬</div>
              {filterStatus === "todas" ? "Sin conversaciones aún" : "Sin conversaciones con este filtro"}
            </div>
          ) : filtered.map(c => {
            const isSel = c.id === selId;
            const col = chanColor(c.channel);
            const sc = CONV_STATUS_COL[c.status] ?? "#64748B";
            const av = c.customer?.name ? initials(c.customer.name) : "?";
            return (
              <button key={c.id} onClick={() => setSelId(c.id)} style={{ display: "block", width: "100%", padding: "11px 13px", border: "none", cursor: "pointer", textAlign: "left", fontFamily: "inherit", background: isSel ? "var(--accent-bg)" : "transparent", borderLeft: isSel ? "3px solid var(--accent)" : "3px solid transparent", borderBottom: "1px solid var(--border-subtle)", transition: "all 0.15s" }}>
                <div style={{ display: "flex", gap: 9, alignItems: "flex-start" }}>
                  <div style={{ position: "relative", flexShrink: 0 }}>
                    <div style={{ width: 36, height: 36, borderRadius: "50%", background: `${col}22`, border: `2px solid ${col}`, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 11, fontWeight: 700, color: col }}>{av}</div>
                    <div style={{ position: "absolute", bottom: 0, right: 0, width: 9, height: 9, borderRadius: "50%", background: sc, border: "2px solid var(--surface)" }} />
                  </div>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <div style={{ fontSize: 12, fontWeight: 600, color: "var(--text-1)", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis", maxWidth: 120 }}>{c.customer?.name ?? "Cliente"}</div>
                      <span style={{ fontSize: 9, color: "var(--text-4)", flexShrink: 0 }}>{elapsed(c.last_message_at)}</span>
                    </div>
                    <div style={{ display: "flex", alignItems: "center", gap: 5, marginTop: 2 }}>
                      <span style={{ fontSize: 8, padding: "1px 5px", borderRadius: 3, background: `${col}20`, color: col, fontWeight: 700, textTransform: "uppercase", flexShrink: 0 }}>{chanLabel(c.channel).replace(" Widget", "")}</span>
                      <span style={{ fontSize: 10, color: sc, overflow: "hidden", whiteSpace: "nowrap", textOverflow: "ellipsis", flex: 1 }}>{CONV_STATUS_LBL[c.status] ?? c.status}</span>
                    </div>
                  </div>
                </div>
              </button>
            );
          })}
        </div>

        <div style={{ padding: "9px 13px", borderTop: "1px solid var(--border)", display: "flex", justifyContent: "space-around", background: "var(--surface-alt)" }}>
          {[
            { val: activeCount,     label: "activas",   col: "var(--accent)" },
            { val: waitingCount,    label: "en espera", col: "#FBBF24" },
            { val: convList.length, label: "total",     col: "var(--text-3)" },
          ].map(s => (
            <div key={s.label} style={{ textAlign: "center" }}>
              <div style={{ fontSize: 16, fontWeight: 800, color: s.col }}>{s.val}</div>
              <div style={{ fontSize: 8, color: "var(--text-4)", textTransform: "uppercase", letterSpacing: 0.3 }}>{s.label}</div>
            </div>
          ))}
        </div>
      </div>

      {/* COL 2: chat */}
      <div style={{ flex: 1, display: "flex", flexDirection: "column", overflow: "hidden", minWidth: 0 }}>
        {selConv ? (
          <>
            <div style={{ padding: "11px 18px", borderBottom: "1px solid var(--border)", display: "flex", justifyContent: "space-between", alignItems: "center", flexShrink: 0, background: "var(--surface)" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <div style={{ position: "relative" }}>
                  <div style={{ width: 34, height: 34, borderRadius: "50%", background: `${selColor}22`, border: `2px solid ${selColor}`, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 11, fontWeight: 700, color: selColor }}>{selAvatar}</div>
                  <div style={{ position: "absolute", bottom: 0, right: 0, width: 9, height: 9, borderRadius: "50%", background: CONV_STATUS_COL[selStatus] ?? "#64748B", border: "2px solid var(--surface)" }} />
                </div>
                <div>
                  <div style={{ fontSize: 14, fontWeight: 700, color: "var(--text-1)" }}>{selConv.customer?.name ?? "Cliente"}</div>
                  <div style={{ display: "flex", alignItems: "center", gap: 7, marginTop: 1 }}>
                    <ChannelChip name={chanLabel(selConv.channel)} color={selColor} />
                    <span style={{ fontSize: 10, color: CONV_STATUS_COL[selStatus] ?? "#64748B" }}>{CONV_STATUS_LBL[selStatus] ?? selStatus}</span>
                  </div>
                </div>
              </div>
              <span style={{ fontSize: 10, color: "var(--text-4)", padding: "4px 10px", borderRadius: 6, background: "var(--surface-alt)", border: "1px solid var(--border-subtle)" }}>Conv #{selConv.id}</span>
            </div>

            <div style={{ flex: 1, overflowY: "auto", padding: "16px 20px", display: "flex", flexDirection: "column", gap: 10 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8, margin: "4px 0" }}>
                <div style={{ flex: 1, height: 1, background: "var(--border-subtle)" }} />
                <span style={{ fontSize: 9, color: "var(--text-4)", padding: "2px 8px", borderRadius: 10, background: "var(--surface-alt)" }}>Hoy</span>
                <div style={{ flex: 1, height: 1, background: "var(--border-subtle)" }} />
              </div>
              {msgsLoading && rawMsgs.length === 0 && <div style={{ textAlign: "center", color: "var(--text-4)", fontSize: 12, padding: 20 }}>Cargando mensajes…</div>}
              {rawMsgs.map((m: MessageItem) => {
                const isAgent  = m.sender_type === "agent";
                const isBot    = m.sender_type === "bot";
                const isSystem = m.sender_type === "system";
                if (isSystem) return <div key={m.id} style={{ textAlign: "center", fontSize: 9, color: "var(--text-4)", padding: "2px 0" }}>{m.body}</div>;
                const col  = isAgent ? "var(--accent)" : isBot ? "#8B5CF6" : selColor;
                const name = isAgent ? (m.agent_name ?? "Agente") : isBot ? "Bot IA" : (selConv.customer?.name ?? "Cliente");
                const tStr = new Date(m.created_at).toLocaleTimeString("es-CO", { hour: "2-digit", minute: "2-digit" });
                return (
                  <div key={m.id} style={{ display: "flex", flexDirection: "column", alignItems: isAgent ? "flex-end" : "flex-start", gap: 3, animation: "fadeInUp 0.25s ease both" }}>
                    <div style={{ fontSize: 9, color: "var(--text-4)", display: "flex", alignItems: "center", gap: 5, flexDirection: isAgent ? "row-reverse" : "row" }}>
                      <div style={{ width: 16, height: 16, borderRadius: "50%", background: `${col}25`, border: `1px solid ${col}50`, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 8, color: col, fontWeight: 700 }}>{isAgent ? "A" : isBot ? "🤖" : selAvatar[0]}</div>
                      <span style={{ color: col, fontWeight: 600 }}>{name}</span>
                      <span>{tStr}</span>
                    </div>
                    <div style={{ maxWidth: "68%", padding: "9px 13px", borderRadius: 12, borderBottomRightRadius: isAgent ? 2 : 12, borderBottomLeftRadius: isAgent ? 12 : 2, background: isAgent ? "var(--accent)" : isBot ? "#8B5CF610" : "var(--surface-alt2)", border: isAgent ? "none" : `1px solid ${col}25`, fontSize: 12, color: isAgent ? "var(--surface-nav)" : "var(--text-1)", lineHeight: 1.6, wordBreak: "break-word", boxShadow: isAgent ? "0 2px 10px var(--accent)35" : "none" }}>{m.body}</div>
                  </div>
                );
              })}
              <div ref={msgsEndRef} />
            </div>

            <div style={{ padding: "12px 18px", borderTop: "1px solid var(--border)", flexShrink: 0, background: "var(--surface)" }}>
              <div style={{ display: "flex", gap: 8, alignItems: "flex-end" }}>
                <input
                  ref={inputRef}
                  value={inputMsg}
                  onChange={e => setInputMsg(e.target.value)}
                  onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); handleSend(); } }}
                  placeholder={wsReady ? `Responder a ${selConv.customer?.name ?? "cliente"}… (Enter)` : "Conectando WebSocket…"}
                  disabled={!wsReady}
                  style={{ flex: 1, padding: "11px 14px", borderRadius: 10, background: "var(--surface-alt2)", border: "1px solid var(--border)", color: "var(--text-1)", fontSize: 13, fontFamily: "inherit", outline: "none", transition: "border-color 0.15s", opacity: wsReady ? 1 : 0.5 }}
                  onFocus={e => (e.target.style.borderColor = "var(--accent)")}
                  onBlur={e => (e.target.style.borderColor = "var(--border)")}
                />
                <button onClick={handleSend} disabled={!inputMsg.trim() || !wsReady} style={{ padding: "11px 18px", borderRadius: 10, background: "var(--accent)", border: "none", cursor: "pointer", color: "var(--surface-nav)", display: "flex", alignItems: "center", gap: 6, fontSize: 12, fontWeight: 600, fontFamily: "inherit", opacity: inputMsg.trim() && wsReady ? 1 : 0.4, transition: "all 0.15s", boxShadow: inputMsg.trim() && wsReady ? "0 2px 12px var(--accent)40" : "none" }}>{IC.send} Enviar</button>
              </div>
              <div style={{ fontSize: 9, color: "var(--text-4)", marginTop: 5, display: "flex", alignItems: "center", gap: 6 }}>
                <div style={{ width: 5, height: 5, borderRadius: "50%", background: wsReady ? "#10B981" : "#EF4444", animation: "pulse 2s infinite" }} />
                {wsReady ? "En línea · tiempo real" : "Sin WS — inicia sesión para enviar"}
                {" · "}{rawMsgs.length} mensajes
              </div>
            </div>
          </>
        ) : (
          <div style={{ flex: 1, display: "flex", alignItems: "center", justifyContent: "center", flexDirection: "column", gap: 12, padding: 24, textAlign: "center" }}>
            <div style={{ fontSize: 40, opacity: 0.3 }}>💬</div>
            <div style={{ fontSize: 14, fontWeight: 600, color: "var(--text-3)" }}>
              {convLoading ? "Cargando conversaciones…" : convList.length === 0 ? "Sin conversaciones aún" : "Selecciona una conversación"}
            </div>
            {!convLoading && convList.length === 0 && (
              <div style={{ fontSize: 11, color: "var(--text-4)", maxWidth: 280 }}>
                Las conversaciones del chat widget aparecerán aquí en tiempo real cuando los clientes escriban al soporte.
              </div>
            )}
          </div>
        )}
      </div>

      {/* COL 3: ficha del cliente */}
      {selConv && (
        <div style={{ width: 248, flexShrink: 0, borderLeft: "1px solid var(--border)", display: "flex", flexDirection: "column", overflow: "hidden", background: "var(--surface)" }}>
          <div style={{ padding: "18px 14px 14px", borderBottom: "1px solid var(--border)", textAlign: "center", background: "var(--surface-alt)" }}>
            <div style={{ width: 48, height: 48, borderRadius: "50%", background: `${selColor}22`, border: `2px solid ${selColor}`, display: "flex", alignItems: "center", justifyContent: "center", fontSize: 15, fontWeight: 700, color: selColor, margin: "0 auto 10px" }}>{selAvatar}</div>
            <div style={{ fontSize: 14, fontWeight: 700, color: "var(--text-1)" }}>{selConv.customer?.name ?? "Cliente"}</div>
            <div style={{ fontSize: 11, color: "var(--text-3)", marginTop: 2 }}>{selConv.customer?.email ?? "—"}</div>
            <div style={{ display: "flex", justifyContent: "center", gap: 6, marginTop: 8 }}>
              <span style={{ fontSize: 10, fontWeight: 600, padding: "3px 10px", borderRadius: 20, background: `${CONV_STATUS_COL[selStatus] ?? "#64748B"}20`, color: CONV_STATUS_COL[selStatus] ?? "#64748B" }}>{CONV_STATUS_LBL[selStatus] ?? selStatus}</span>
            </div>
          </div>

          <div style={{ flex: 1, overflowY: "auto", padding: "12px 14px", display: "flex", flexDirection: "column", gap: 9 }}>
            <div style={{ fontSize: 9, color: "var(--text-4)", textTransform: "uppercase", letterSpacing: 0.6, fontWeight: 700, marginBottom: 2 }}>Información</div>
            {[
              { icon: "🌐", label: "Canal",         val: chanLabel(selConv.channel) },
              { icon: "🤖", label: "Atendido por",  val: selConv.assigned_agent ? selConv.assigned_agent.name : "Bot IA" },
              { icon: "⏱",  label: "Iniciada",      val: elapsed(selConv.created_at) },
              { icon: "🔁", label: "Último mensaje", val: elapsed(selConv.last_message_at) },
              { icon: "🆔", label: "Conv ID",        val: `#${selConv.id}` },
            ].map(row => (
              <div key={row.label} style={{ display: "flex", gap: 8, alignItems: "flex-start", padding: "7px 9px", borderRadius: 8, background: "var(--surface-alt)", border: "1px solid var(--border-subtle)" }}>
                <div style={{ fontSize: 13, flexShrink: 0, width: 18, textAlign: "center" }}>{row.icon}</div>
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontSize: 8, color: "var(--text-4)", textTransform: "uppercase", letterSpacing: 0.4, marginBottom: 1 }}>{row.label}</div>
                  <div style={{ fontSize: 11, color: "var(--text-1)", fontWeight: 500, wordBreak: "break-all" }}>{row.val}</div>
                </div>
              </div>
            ))}
          </div>

          <div style={{ padding: "10px 12px", borderTop: "1px solid var(--border)", display: "flex", flexDirection: "column", gap: 5 }}>
            <div style={{ fontSize: 9, color: "var(--text-4)", textTransform: "uppercase", letterSpacing: 0.5, marginBottom: 2 }}>Acciones</div>
            {([
              { label: "Asignar a mí", col: "var(--accent)", action: () => { wsRef.current?.send(JSON.stringify({ type: "conversation.accept", conversation_id: selId })); } },
              { label: "Marcar como resuelto", col: "#10B981", action: () => { if (!confirm("¿Marcar esta conversación como resuelta?")) return; wsRef.current?.send(JSON.stringify({ type: "conversation.resolve", conversation_id: selId })); } },
              { label: "Ver historial completo", col: "#8B5CF6", action: () => { window.open(`${BACKEND_BASE}/api/conversations/${selId}/`, "_blank"); } },
            ] as { label: string; col: string; action: () => void }[]).map(a => (
              <button key={a.label} onClick={() => a.action()} style={{ padding: "7px 10px", borderRadius: 7, border: `1px solid ${a.col}30`, background: `${a.col}10`, color: a.col, cursor: "pointer", fontFamily: "inherit", fontSize: 10, fontWeight: 600, textAlign: "left", transition: "background 0.15s" }}
                onMouseEnter={e => (e.currentTarget.style.background = `${a.col}22`)}
                onMouseLeave={e => (e.currentTarget.style.background = `${a.col}10`)}
              >{a.label}</button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
