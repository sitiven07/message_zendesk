"""
Salida a canales externos (BR-OUT-01..10) y acuses de Meta (BR-OUT-09).

- `on_message` es el hook que `conversations.services` invoca tras el commit de cada mensaje
  público nuevo del bot o de un agente: crea la `OutboundDelivery` y encola `deliver_message`.
- `deliver` entrega EN ORDEN las pendientes de una conversación, con un candado por
  conversación (`cache.add`): dos workers nunca envían a la vez al mismo cliente.
- Clasificación de fallos: transitorio → reintento con full jitter (en la tarea);
  ventana → `blocked_window`; destinatario → `failed` con nota; permanente → `failed`,
  nota y alerta `channel.misconfigured` (se auto-resuelve con el siguiente envío exitoso).
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from django.conf import settings
from django.core.cache import cache
from django.db.models import F
from django.utils import timezone

from apps.conversations import realtime
from apps.conversations import services as conversations
from apps.conversations.models import Message
from apps.integrations.resilience import TransientError

from . import adapters
from .adapters.base import SendError, next_status
from .models import Channel, ChannelInbound, OutboundDelivery

log = logging.getLogger(__name__)

SEND_LOCK_S = 30
WINDOW_NOTE = "Ventana de 24 h cerrada: el cliente debe escribir primero. Este mensaje no se envió."
KIND_LABEL = {Channel.Kind.WHATSAPP: "WhatsApp", Channel.Kind.MESSENGER: "Messenger"}


def _cfg(key: str):
    return settings.CHANNELS_PLATFORM[key]


# ------------------------------------------------------------ hook (BR-OUT-01/02)
def on_message(msg: Message) -> None:
    conv = msg.conversation
    channel = (
        Channel.objects.filter(pk=conv.channel_id, kind__in=Channel.EXTERNAL_KINDS, is_active=True).only("id").first()
    )
    if channel is None:
        return  # web (widget) o canal inactivo: nada que enviar
    OutboundDelivery.objects.get_or_create(message=msg, defaults={"conversation_id": conv.id, "channel": channel})
    enqueue(conv.id)


def enqueue(conversation_id: int) -> bool:
    from apps.conversations.dispatch import safe_delay

    from .tasks import deliver_message

    return bool(safe_delay(deliver_message, conversation_id, queue="callbacks"))


# ------------------------------------------------------------ publicación
def publish(delivery: OutboundDelivery) -> None:
    realtime.publish(realtime.conv_staff_group(delivery.conversation_id), "delivery.updated", delivery.as_dict())


def _set(delivery: OutboundDelivery, status: str, *, external_id: str = "", code: str = "", error: str = "") -> None:
    delivery.status = status
    delivery.error_code = code[:40]
    delivery.error = error[:300]
    fields = ["status", "error_code", "error", "updated_at"]
    if external_id:
        delivery.external_id = external_id[:128]
        fields.append("external_id")
    delivery.save(update_fields=fields)
    publish(delivery)


def _note(conversation, text: str) -> None:
    conversations.post_internal_note(conversation, text)


def failure_note(channel: Channel) -> str:
    return f"No se pudo entregar este mensaje por {KIND_LABEL.get(channel.kind, channel.kind)}."


# ------------------------------------------------------------ ventana (BR-OUT-07)
def window_closed(conversation_id: int, *, now=None) -> bool:
    last = (
        Message.objects.filter(conversation_id=conversation_id, sender_type=Message.Sender.CUSTOMER)
        .order_by("-id")
        .values_list("created_at", flat=True)
        .first()
    )
    if last is None:
        return True
    return (now or timezone.now()) - last >= timedelta(hours=int(_cfg("WINDOW_HOURS")))


# ------------------------------------------------------------ entrega (BR-OUT-03..08)
def _author(msg: Message) -> str:
    if msg.sender_type == Message.Sender.AGENT and msg.agent_id:
        return msg.agent.display_name
    return ""


def deliver_one(delivery: OutboundDelivery, *, client=None) -> str:
    """Entrega una pendiente. Lanza TransientError/CircuitOpen para que la tarea reintente."""
    conv, channel, msg = delivery.conversation, delivery.channel, delivery.message
    if window_closed(conv.id):
        _set(delivery, OutboundDelivery.Status.BLOCKED_WINDOW, code="window_closed")
        _note(conv, WINDOW_NOTE)
        return delivery.status
    adapter = adapters.get(channel.kind)
    payloads = adapter.render(msg.body, list((msg.payload or {}).get("options") or []), author=_author(msg))
    OutboundDelivery.objects.filter(pk=delivery.pk).update(attempts=F("attempts") + 1)
    try:
        ids = [adapter.send(channel, conv.external_thread_id, p, client=client).external_id for p in payloads]
    except SendError as exc:
        return _send_failed(delivery, exc)
    _set(delivery, OutboundDelivery.Status.SENT, external_id=ids[-1] if ids else "")
    _resolve_misconfigured(channel)
    return delivery.status


def _send_failed(delivery: OutboundDelivery, exc: SendError) -> str:
    from apps.alerts import services as alerts

    conv, channel = delivery.conversation, delivery.channel
    if exc.category == "window":
        _set(delivery, OutboundDelivery.Status.BLOCKED_WINDOW, code=exc.code, error=exc.message)
        _note(conv, WINDOW_NOTE)
        return delivery.status
    _set(delivery, OutboundDelivery.Status.FAILED, code=exc.code, error=exc.message)
    _note(conv, failure_note(channel))
    if exc.category == "permanent":
        alerts.raise_alert(
            "channel.misconfigured",
            severity="critical",
            source=f"channel:{channel.id}",
            message=f"El canal {channel.name} rechaza los envíos ({exc.code}). Revise sus credenciales.",
            data={"channel_id": channel.id, "code": exc.code},
            auto_resolvable=True,
        )
    log.warning("Entrega %s fallida (%s): %s", delivery.id, exc.category, exc.code)
    return delivery.status


def _resolve_misconfigured(channel: Channel) -> None:
    from apps.alerts import services as alerts

    alerts.resolve_condition("channel.misconfigured", f"channel:{channel.id}")


def _next_pending(conversation_id: int) -> OutboundDelivery | None:
    return (
        OutboundDelivery.objects.select_related("conversation", "channel", "message__agent__user")
        .filter(conversation_id=conversation_id, status=OutboundDelivery.Status.PENDING)
        .order_by("id")
        .first()
    )


def deliver(conversation_id: int, *, client=None) -> str:
    """Entrega en orden todas las pendientes de la conversación (candado por conversación)."""
    lock = f"chsend:{conversation_id}"
    if not cache.add(lock, 1, SEND_LOCK_S):
        raise TransientError("otra entrega de esta conversación está en curso")
    sent = 0
    try:
        while (delivery := _next_pending(conversation_id)) is not None:
            deliver_one(delivery, client=client)
            sent += 1
    finally:
        cache.delete(lock)
    return f"processed:{sent}"


def exhausted(conversation_id: int) -> None:
    """Reintentos agotados: la pendiente más antigua queda `failed` (nota y alerta) y sigue la cola."""
    from apps.alerts import services as alerts

    delivery = _next_pending(conversation_id)
    if delivery is None:
        return
    _set(delivery, OutboundDelivery.Status.FAILED, code="send_exhausted", error="Reintentos agotados")
    _note(delivery.conversation, failure_note(delivery.channel))
    alerts.raise_alert(
        "channel.delivery_failed",
        severity="warning",
        source=f"channel:{delivery.channel_id}",
        message=f"Mensajes sin entregar por {delivery.channel.name} tras reintentos.",
        data={"channel_id": delivery.channel_id, "conversation_id": conversation_id},
    )
    if _next_pending(conversation_id) is not None:
        enqueue(conversation_id)


# ------------------------------------------------------------ acuses (BR-OUT-09)
def apply_status(item: ChannelInbound) -> int:
    """Aplica un acuse; devuelve cuántas entregas cambiaron. Nunca retrocede un estado."""
    incoming = str(item.payload.get("status") or "")
    if item.external_id.startswith("read:"):
        return _apply_read_watermark(item)
    delivery = (
        OutboundDelivery.objects.select_related("conversation", "channel")
        .filter(channel_id=item.channel_id, external_id=item.external_id)
        .first()
    )
    if delivery is None:
        return 0
    new = next_status(delivery.status, incoming)
    if new == delivery.status:
        return 0
    if new == OutboundDelivery.Status.FAILED:
        _set(delivery, new, code="meta_failed", error=str(item.payload.get("error") or ""))
        _note(delivery.conversation, failure_note(delivery.channel))
    else:
        _set(delivery, new)
    return 1


def _apply_read_watermark(item: ChannelInbound) -> int:
    """Messenger: «leído» = todo lo enviado antes del watermark (ms) en ese hilo."""
    try:
        watermark = datetime.fromtimestamp(int(item.payload.get("text") or 0) / 1000, tz=UTC)
    except (TypeError, ValueError, OverflowError, OSError):
        return 0
    qs = OutboundDelivery.objects.filter(
        channel_id=item.channel_id,
        conversation__external_thread_id=item.thread_id,
        status__in=(OutboundDelivery.Status.SENT, OutboundDelivery.Status.DELIVERED),
        created_at__lte=watermark,
    )
    changed = 0
    for delivery in qs.order_by("id")[:200]:
        _set(delivery, OutboundDelivery.Status.READ)
        changed += 1
    return changed
