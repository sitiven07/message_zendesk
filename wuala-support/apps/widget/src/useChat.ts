import {
  AckError,
  type Conversation,
  type Message,
  type SocketState,
  type TypingEvent,
  SupportSocket,
  lastMessageId,
  mergeMessages,
  optimisticMessage,
  wsUrl,
} from "@wuala/support-sdk";
import { useCallback, useEffect, useRef, useState } from "react";

export function useChat(token: string, conversationId: number) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [conversation, setConversation] = useState<Conversation | null>(null);
  const [typing, setTyping] = useState<TypingEvent | null>(null);
  const [state, setState] = useState<SocketState>("connecting");
  const [error, setError] = useState<string | null>(null);
  const socketRef = useRef<SupportSocket | null>(null);
  const lastIdRef = useRef(0);
  const typingTimer = useRef<number>();
  const lastTypingSent = useRef(0);
  const stopTypingTimer = useRef<number>();

  const apply = useCallback((incoming: Message[]) => {
    setMessages((cur) => {
      const next = mergeMessages(cur, incoming);
      lastIdRef.current = lastMessageId(next);
      return next;
    });
  }, []);

  useEffect(() => {
    const socket = new SupportSocket({ url: () => wsUrl("/ws/chat/", { token, after: lastIdRef.current }) });
    socketRef.current = socket;
    const offs = [
      socket.onState(setState),
      socket.on("hello", (d) => {
        setConversation(d.conversation);
        apply(d.messages);
      }),
      socket.on("sync", (d) => d && apply(d.messages)),
      socket.on("message.new", (m: Message) => {
        apply([m]);
        if (m.sender_type !== "customer") setTyping(null);
      }),
      socket.on("conversation.updated", setConversation),
      socket.on("typing", (t: TypingEvent) => {
        if (t.role === "customer") return;
        window.clearTimeout(typingTimer.current);
        setTyping(t.is_typing ? t : null);
        if (t.is_typing) typingTimer.current = window.setTimeout(() => setTyping(null), 8000);
      }),
      socket.on("error", (_d, raw) => setError(raw.message || "Error")),
    ];
    socket.connect();
    return () => {
      offs.forEach((off) => off());
      socket.close();
    };
  }, [token, apply]);

  const deliver = useCallback(async (msg: Message, value?: string) => {
    try {
      await socketRef.current!.request("message.send", {
        body: msg.body,
        value: value ?? null,
        client_msg_id: msg.client_msg_id,
      });
    } catch (e) {
      setMessages((cur) =>
        cur.map((m) => (m.client_msg_id === msg.client_msg_id ? { ...m, pending: false, failed: true } : m)),
      );
      if (e instanceof AckError && e.code !== "timeout") setError(e.message);
    }
  }, []);

  const send = useCallback(
    (body: string, value?: string) => {
      const text = body.trim();
      if (!text) return;
      const msg = optimisticMessage(conversationId, text, "customer", value ? { payload: { value } } : {});
      setMessages((cur) => [...cur, msg]);
      setError(null);
      socketRef.current?.send("typing", { is_typing: false });
      deliver(msg, value);
    },
    [conversationId, deliver],
  );

  // Reintento: mismo client_msg_id → el backend no duplica.
  const retry = useCallback(
    (msg: Message) => {
      setMessages((cur) =>
        cur.map((m) => (m.client_msg_id === msg.client_msg_id ? { ...m, failed: false, pending: true } : m)),
      );
      deliver(msg, msg.payload.value as string | undefined);
    },
    [deliver],
  );

  const notifyTyping = useCallback(() => {
    const now = Date.now();
    if (now - lastTypingSent.current > 2500) {
      socketRef.current?.send("typing", { is_typing: true });
      lastTypingSent.current = now;
    }
    window.clearTimeout(stopTypingTimer.current);
    stopTypingTimer.current = window.setTimeout(() => {
      socketRef.current?.send("typing", { is_typing: false });
      lastTypingSent.current = 0;
    }, 3000);
  }, []);

  return { messages, conversation, typing, state, error, send, retry, notifyTyping };
}
