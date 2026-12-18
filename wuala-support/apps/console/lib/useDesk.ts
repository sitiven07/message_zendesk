"use client";
import { type Message, SupportSocket, lastMessageId, optimisticMessage } from "@wuala/support-sdk";

const WS_BACKEND = process.env.NEXT_PUBLIC_WS_BACKEND || "ws://localhost:8000";
function wsUrl(path: string, params: Record<string, string> = {}) {
  const q = new URLSearchParams(params).toString();
  return `${WS_BACKEND}${path}${q ? "?" + q : ""}`;
}
import { createContext, useCallback, useContext, useEffect, useMemo, useReducer, useRef } from "react";
import { getTokens, logout, refreshAccess } from "./api";
import { type DeskState, initialState, reducer } from "./store";

function notify(title: string, body: string) {
  if (typeof document === "undefined" || document.visibilityState === "visible") return;
  if ("Notification" in window && Notification.permission === "granted") new Notification(title, { body });
}

export function useDeskController() {
  const [state, dispatch] = useReducer(reducer, initialState);
  const stateRef = useRef(state);
  stateRef.current = state;
  const socketRef = useRef<SupportSocket | null>(null);

  const subscribe = useCallback(async (id: number) => {
    const sock = socketRef.current;
    if (!sock) return;
    const after = lastMessageId(stateRef.current.messages[id] || []);
    const data = await sock.request("conversation.subscribe", { conversation_id: id, after });
    dispatch({ type: "detail", id, data });
  }, []);

  useEffect(() => {
    const socket = new SupportSocket({ url: () => wsUrl("/ws/agent/", { token: getTokens()?.access || "" }) });
    socketRef.current = socket;
    const offs = [
      socket.onState((s) => dispatch({ type: "socket", state: s })),
      socket.on("hello", (data) => {
        dispatch({ type: "hello", data });
        const sel = stateRef.current.selectedId;
        if (sel) subscribe(sel).catch(() => undefined);
      }),
      socket.on("queue.changed", (c) => dispatch({ type: "upsert", conversation: c })),
      socket.on("conversation.updated", (c) => dispatch({ type: "upsert", conversation: c })),
      socket.on("conversation.assigned", (c) => {
        dispatch({ type: "upsert", conversation: c });
        if (c.assigned_agent?.id === stateRef.current.me?.id) {
          notify("Nuevo caso asignado", `${c.customer?.name} · ${c.topic || c.category || "Soporte"}`);
        }
      }),
      socket.on("message.new", (m: Message) => {
        dispatch({ type: "message", message: m });
        if (m.sender_type === "customer") notify("Nuevo mensaje", m.body.slice(0, 80));
      }),
      socket.on("conversation.event", (e) => dispatch({ type: "event", event: e })),
      socket.on("correction.updated", (c) => dispatch({ type: "correction", correction: c })),
      socket.on("typing", (t) => dispatch({ type: "typing", typing: t })),
      socket.on("agent.status", (d) => dispatch({ type: "agentStatus", ...d })),
      socket.on("fatal", async () => {
        if (await refreshAccess()) socket.connect();
        else logout();
      }),
    ];
    socket.connect();
    if (typeof window !== "undefined" && "Notification" in window && Notification.permission === "default") {
      Notification.requestPermission();
    }
    return () => {
      offs.forEach((off) => off());
      socket.close();
    };
  }, [subscribe]);

  const actions = useMemo(
    () => ({
      select: (id: number | null) => {
        dispatch({ type: "select", id });
        if (id) subscribe(id).catch(() => undefined);
      },
      setTab: (tab: DeskState["tab"]) => dispatch({ type: "tab", tab }),
      send: (id: number, body: string, internal: boolean) => {
        const msg = optimisticMessage(id, body, "agent", {
          agent_name: stateRef.current.me?.name || null,
          visibility: internal ? "internal" : "public",
        });
        dispatch({ type: "messages", id, messages: [msg] });
        return socketRef
          .current!.request("message.send", { conversation_id: id, body, internal, client_msg_id: msg.client_msg_id })
          .catch((e) => {
            dispatch({ type: "msgFailed", id, client_msg_id: msg.client_msg_id! });
            throw e;
          });
      },
      typing: (id: number, isTyping: boolean) =>
        socketRef.current?.send("typing", { conversation_id: id, is_typing: isTyping }),
      accept: (id: number) => socketRef.current!.request("conversation.accept", { conversation_id: id }),
      resolve: (id: number) => socketRef.current!.request("conversation.resolve", { conversation_id: id }),
      transfer: (id: number, target: { to_agent_id?: number; to_level?: number }, note: string) =>
        socketRef.current!.request("conversation.transfer", { conversation_id: id, ...target, note }),
      approve: (correctionId: number) =>
        socketRef.current!.request("correction.approve", { correction_id: correctionId }),
      reject: (correctionId: number, reason: string) =>
        socketRef.current!.request("correction.reject", { correction_id: correctionId, reason }),
      setStatus: (status: string) => socketRef.current!.request("agent.status", { status }),
    }),
    [subscribe],
  );

  return { state, actions };
}

export type Desk = ReturnType<typeof useDeskController>;
export const DeskContext = createContext<Desk | null>(null);
export const useDesk = () => useContext(DeskContext)!;
