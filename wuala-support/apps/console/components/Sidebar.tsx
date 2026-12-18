"use client";
import type { Conversation } from "@wuala/support-sdk";
import { useEffect, useState } from "react";
import { mineList, queueList } from "../lib/store";
import { useDesk } from "../lib/useDesk";
import { CHANNEL_LABEL, since } from "../lib/format";

export function Sidebar() {
  const { state, actions } = useDesk();
  const [, tick] = useState(0);
  useEffect(() => {
    const t = window.setInterval(() => tick((n) => n + 1), 15000);
    return () => window.clearInterval(t);
  }, []);

  const mine = mineList(state);
  const queue = queueList(state);
  const list = state.tab === "mine" ? mine : queue;
  const activeMine = mine.filter((c) => c.status === "assigned").length;

  return (
    <aside className="sidebar">
      <div className="tabs">
        <button
          className={state.tab === "mine" ? "active" : ""}
          onClick={() => actions.setTab("mine")}
        >
          Mis casos <b>{activeMine}</b>
        </button>
        <button
          className={state.tab === "queue" ? "active" : ""}
          onClick={() => actions.setTab("queue")}
        >
          Cola <b className={queue.length ? "hot" : ""}>{queue.length}</b>
        </button>
      </div>
      <div className="list">
        {list.length === 0 && (
          <div className="empty">
            {state.tab === "mine" ? "No tienes casos asignados." : "La cola está vacía 🎉"}
          </div>
        )}
        {list.map((c) => (
          <Item
            key={c.id}
            c={c}
            selected={state.selectedId === c.id}
            unread={state.unread[c.id] || 0}
            onClick={() => actions.select(c.id)}
          />
        ))}
      </div>
    </aside>
  );
}

function Item({
  c,
  selected,
  unread,
  onClick,
}: {
  c: Conversation;
  selected: boolean;
  unread: number;
  onClick: () => void;
}) {
  const waiting = c.status === "queued";
  const channelLabel = c.channel ? (CHANNEL_LABEL[c.channel] ?? c.channel) : null;
  return (
    <button className={`item${selected ? " selected" : ""} ${c.status}`} onClick={onClick}>
      <div className="item-top">
        <strong>{c.customer?.name}</strong>
        <span className="muted">{since(waiting ? c.queued_at : c.last_message_at)}</span>
      </div>
      <div className="item-sub">
        #{c.id} · {c.topic || c.category || "Sin tema"}
        {channelLabel && <span className="item-channel">{channelLabel}</span>}
      </div>
      <div className="item-tags">
        <span className="tag">N{c.required_level}</span>
        {c.priority != null && c.priority <= 2 && <span className="tag urgent">Prioridad</span>}
        {c.status === "resolved" && <span className="tag ok">Resuelto</span>}
        {unread > 0 && <span className="badge">{unread}</span>}
      </div>
    </button>
  );
}
