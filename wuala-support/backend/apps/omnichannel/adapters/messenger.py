"""Adaptador de Facebook Messenger (Send API) (FR-07, BR-IN-08/09, BR-OUT-04/05/06)."""

from __future__ import annotations

from . import graph
from .base import QUICK_REPLIES, InboundEvent, OutboundPayload, SendResult, clip, layout, numbered, split_text

KIND = "messenger"
MAX_TEXT = 2000

MEDIA_LABELS = {
    "image": "📷 Imagen recibida",
    "video": "🎬 Video recibido",
    "audio": "🎤 Audio recibido",
    "file": "📄 Documento recibido",
    "location": "📍 Ubicación recibida",
    "fallback": "🔗 Enlace recibido",
}


def _messaging(doc: dict):
    if not isinstance(doc, dict) or doc.get("object") != "page":
        return
    for entry in doc.get("entry") or []:
        page_id = str((entry or {}).get("id") or "")
        for item in (entry or {}).get("messaging") or []:
            if isinstance(item, dict):
                yield page_id, item


def entry_ids(doc: dict) -> list[str]:
    return sorted({page_id for page_id, _ in _messaging(doc) if page_id})


def _message_event(page_id: str, psid: str, msg: dict) -> InboundEvent | None:
    mid = str(msg.get("mid") or "")
    if not mid or msg.get("is_echo"):
        return None  # los ecos son nuestros propios envíos
    base = {"kind": "message", "entry_id": page_id, "external_id": mid[:128], "thread_id": psid}
    quick = msg.get("quick_reply") or {}
    if msg.get("text"):
        value = str(quick.get("payload") or "") or None
        return InboundEvent(**base, text=str(msg["text"]), value=value)
    attachments = [a for a in msg.get("attachments") or [] if isinstance(a, dict)]
    if attachments:
        type_ = str(attachments[0].get("type") or "fallback")
        label = MEDIA_LABELS.get(type_, MEDIA_LABELS["fallback"])
        return InboundEvent(**base, text=label, media={"type": type_})
    return None


def parse(doc: dict) -> list[InboundEvent]:
    events: list[InboundEvent] = []
    for page_id, item in _messaging(doc):
        psid = str((item.get("sender") or {}).get("id") or "")[:64]
        if not psid:
            continue
        if isinstance(item.get("message"), dict):
            if event := _message_event(page_id, psid, item["message"]):
                events.append(event)
        elif isinstance(item.get("postback"), dict):
            pb = item["postback"]
            mid = str(pb.get("mid") or f"pb:{psid}:{item.get('timestamp', '')}")
            events.append(
                InboundEvent(
                    kind="message",
                    entry_id=page_id,
                    external_id=mid[:128],
                    thread_id=psid,
                    text=str(pb.get("title") or pb.get("payload") or ""),
                    value=str(pb.get("payload") or "") or None,
                )
            )
        elif isinstance(item.get("delivery"), dict):
            for mid in item["delivery"].get("mids") or []:
                events.append(
                    InboundEvent(
                        kind="status", entry_id=page_id, external_id=str(mid)[:128], thread_id=psid, status="delivered"
                    )
                )
        elif isinstance(item.get("read"), dict):
            # Messenger informa la lectura por "watermark" (todo lo anterior a ese instante).
            watermark = str(item["read"].get("watermark") or "")
            events.append(
                InboundEvent(
                    kind="status",
                    entry_id=page_id,
                    external_id=f"read:{psid}:{watermark}"[:128],
                    thread_id=psid,
                    status="read",
                    text=watermark,
                )
            )
    return events


def render(text: str, options: list[dict], *, author: str = "") -> list[OutboundPayload]:
    text = f"{author}: {text}" if author else text
    if layout(KIND, len(options)) != QUICK_REPLIES:
        parts = split_text(numbered(text, options) if options else text, MAX_TEXT)
        return [OutboundPayload({"messaging_type": "RESPONSE", "message": {"text": p}}) for p in parts]
    parts = split_text(text or "Elige una opción:", MAX_TEXT)
    head = [OutboundPayload({"messaging_type": "RESPONSE", "message": {"text": p}}) for p in parts[:-1]]
    quick = [
        {"content_type": "text", "title": clip(o.get("label", ""), 20), "payload": str(o.get("value", ""))[:1000]}
        for o in options
    ]
    last = {"messaging_type": "RESPONSE", "message": {"text": parts[-1], "quick_replies": quick}}
    return [*head, OutboundPayload(last)]


def send(channel, thread_id: str, payload: OutboundPayload, *, client=None) -> SendResult:
    body = {"recipient": {"id": thread_id}, **payload.body}
    data = graph.post(channel, f"{channel.external_id}/messages", body, client=client)
    return SendResult(external_id=str(data.get("message_id") or "")[:128])
