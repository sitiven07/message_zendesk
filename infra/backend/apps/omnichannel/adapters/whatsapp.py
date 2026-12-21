"""Adaptador de WhatsApp Cloud API (FR-07, BR-IN-08/09, BR-OUT-04/05/06)."""

from __future__ import annotations

from . import graph
from .base import BUTTONS, LIST, InboundEvent, OutboundPayload, SendResult, clip, layout, numbered, split_text

KIND = "whatsapp"
MAX_TEXT = 4096
MAX_INTERACTIVE_BODY = 1024
DEFAULT_PROMPT = "Elige una opción:"

MEDIA_LABELS = {
    "image": "📷 Imagen recibida",
    "video": "🎬 Video recibido",
    "audio": "🎤 Audio recibido",
    "voice": "🎤 Audio recibido",
    "document": "📄 Documento recibido",
    "sticker": "💬 Sticker recibido",
    "location": "📍 Ubicación recibida",
    "contacts": "👤 Contacto recibido",
}


def _changes(doc: dict):
    if not isinstance(doc, dict) or doc.get("object") != "whatsapp_business_account":
        return
    for entry in doc.get("entry") or []:
        for change in (entry or {}).get("changes") or []:
            value = (change or {}).get("value")
            if (change or {}).get("field") == "messages" and isinstance(value, dict):
                yield value


def entry_ids(doc: dict) -> list[str]:
    ids = {str((v.get("metadata") or {}).get("phone_number_id") or "") for v in _changes(doc)}
    return sorted(i for i in ids if i)


def _message_event(entry_id: str, msg: dict, names: dict[str, str]) -> InboundEvent | None:
    sender, mid, type_ = str(msg.get("from") or ""), str(msg.get("id") or ""), msg.get("type")
    if not sender or not mid:
        return None
    base = {"kind": "message", "entry_id": entry_id, "external_id": mid, "thread_id": sender[:64]}
    base["profile_name"] = names.get(sender, "")
    if type_ == "text":
        return InboundEvent(**base, text=str((msg.get("text") or {}).get("body") or ""))
    if type_ == "interactive":
        inter = msg.get("interactive") or {}
        reply = inter.get("button_reply") or inter.get("list_reply") or {}
        return InboundEvent(**base, text=str(reply.get("title") or ""), value=str(reply.get("id") or "") or None)
    if type_ == "button":
        button = msg.get("button") or {}
        return InboundEvent(**base, text=str(button.get("text") or ""), value=str(button.get("payload") or "") or None)
    if type_ in MEDIA_LABELS:
        media = msg.get(type_) if isinstance(msg.get(type_), dict) else {}
        info = {"type": type_, "id": str(media.get("id") or "")[:128], "mime": str(media.get("mime_type") or "")[:80]}
        return InboundEvent(**base, text=MEDIA_LABELS[type_], media={k: v for k, v in info.items() if v})
    return None  # reacciones, ediciones, tipos desconocidos: se ignoran (BR-IN-05)


def parse(doc: dict) -> list[InboundEvent]:
    events: list[InboundEvent] = []
    for value in _changes(doc):
        entry_id = str((value.get("metadata") or {}).get("phone_number_id") or "")
        names = {
            str(c.get("wa_id")): str((c.get("profile") or {}).get("name") or "")
            for c in value.get("contacts") or []
            if isinstance(c, dict)
        }
        for msg in value.get("messages") or []:
            if isinstance(msg, dict) and (event := _message_event(entry_id, msg, names)):
                events.append(event)
        for st in value.get("statuses") or []:
            if not isinstance(st, dict) or not st.get("id"):
                continue
            errors = st.get("errors") or []
            error = str((errors[0] or {}).get("title") or "") if errors and isinstance(errors[0], dict) else ""
            events.append(
                InboundEvent(
                    kind="status",
                    entry_id=entry_id,
                    external_id=str(st["id"])[:128],
                    thread_id=str(st.get("recipient_id") or "")[:64],
                    status=str(st.get("status") or ""),
                    error=error,
                )
            )
    return events


def render(text: str, options: list[dict], *, author: str = "") -> list[OutboundPayload]:
    text = f"*{author}*: {text}" if author else text
    style = layout(KIND, len(options))
    if style not in (BUTTONS, LIST):
        parts = split_text(numbered(text, options) if options else text, MAX_TEXT)
        return [OutboundPayload({"type": "text", "text": {"body": p, "preview_url": False}}) for p in parts]
    parts = split_text(text or DEFAULT_PROMPT, MAX_INTERACTIVE_BODY)
    head = [OutboundPayload({"type": "text", "text": {"body": p, "preview_url": False}}) for p in parts[:-1]]
    body = {"text": parts[-1] or DEFAULT_PROMPT}
    if style == BUTTONS:
        action = {
            "buttons": [
                {"type": "reply", "reply": {"id": str(o.get("value", ""))[:256], "title": clip(o.get("label", ""), 20)}}
                for o in options
            ]
        }
    else:
        rows = [{"id": str(o.get("value", ""))[:200], "title": clip(o.get("label", ""), 24)} for o in options]
        action = {"button": "Ver opciones", "sections": [{"title": "Opciones", "rows": rows}]}
    kind = "button" if style == BUTTONS else "list"
    return [
        *head,
        OutboundPayload({"type": "interactive", "interactive": {"type": kind, "body": body, "action": action}}),
    ]


def send(channel, thread_id: str, payload: OutboundPayload, *, client=None) -> SendResult:
    body = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": thread_id, **payload.body}
    data = graph.post(channel, f"{channel.external_id}/messages", body, client=client)
    messages = data.get("messages") or [{}]
    return SendResult(external_id=str((messages[0] or {}).get("id") or "")[:128])
