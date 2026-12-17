"""
Procesamiento de la bandeja de Meta (BR-IN-06..09), efecto una sola vez.

`claim` toma el evento con `select_for_update(skip_locked)`; los mensajes del cliente se
guardan con un `client_msg_id` derivado del id de Meta, así un reintento nunca duplica.
"""

from __future__ import annotations

import hashlib
import logging
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from apps.conversations import services as conversations
from apps.integrations.resilience import TransientError

from .models import Channel, ChannelInbound

log = logging.getLogger(__name__)

STALE_AFTER_S = 60
ORPHAN_AFTER_S = 300
THREAD_LOCK_S = 30
PREFIX = {Channel.Kind.WHATSAPP: "wa", Channel.Kind.MESSENGER: "fb"}


def claim(inbound_id: int) -> ChannelInbound | None:
    with transaction.atomic():
        item = (
            ChannelInbound.objects.select_for_update(skip_locked=True, of=("self",))
            .select_related("channel")
            .filter(pk=inbound_id)
            .first()
        )
        if item is None or item.is_final:
            return None
        item.status = ChannelInbound.Status.PROCESSING
        item.attempts += 1
        item.started_at = item.started_at or timezone.now()
        item.save(update_fields=["status", "attempts", "started_at"])
    return item


def finish(inbound_id: int, status: str, *, conversation_id: int | None = None, error_code: str = "") -> None:
    ChannelInbound.objects.filter(pk=inbound_id).exclude(status__in=ChannelInbound.FINAL).update(
        status=status, conversation_id=conversation_id, error_code=error_code[:40], finished_at=timezone.now()
    )


def client_msg_id(channel: Channel, external_id: str) -> str:
    return f"{PREFIX.get(channel.kind, 'ch')}:{hashlib.sha256(external_id.encode()).hexdigest()[:40]}"


def customer_key(channel: Channel, thread_id: str) -> str:
    return f"{channel.kind}:{channel.id}:{thread_id}"[:64]


def default_name(channel: Channel, thread_id: str, profile_name: str) -> str:
    if profile_name:
        return profile_name[:120]
    if channel.kind == Channel.Kind.WHATSAPP:
        return "Cliente WhatsApp"
    return f"Cliente Messenger ····{thread_id[-4:]}"


def _text(payload: dict) -> str:
    text = str(payload.get("text") or "").strip()
    if not text:
        text = "(mensaje vacío)"
    return text if len(text) <= 4000 else text[:3999] + "…"


def handle_message(item: ChannelInbound) -> int:
    """Hilo → conversación (BR-IN-07) y mensaje del cliente (BR-IN-08/09). Devuelve la conversación."""
    channel, thread, payload = item.channel, item.thread_id, item.payload
    # Un hilo nuevo no debe abrir dos conversaciones si llegan dos mensajes a la vez.
    lock = f"chthread:{channel.id}:{thread}"
    if not cache.add(lock, 1, THREAD_LOCK_S):
        raise TransientError("hilo ocupado: se reintenta")
    try:
        with transaction.atomic():
            conv = conversations.find_thread_conversation(channel.id, thread)
            if conv is None:
                key = customer_key(channel, thread)
                conv = conversations.open_conversation(
                    name=default_name(channel, thread, payload.get("profile_name", "")),
                    phone=thread[:30] if channel.kind == Channel.Kind.WHATSAPP else "",
                    external_id=key,
                    customer=conversations.find_customer(key),
                    channel=channel,
                    external_thread_id=thread,
                    start_bot=False,  # el primer mensaje recibe el saludo (estado "start")
                )
            conversations.post_customer_message(
                conv.id,
                body=_text(payload),
                value=payload.get("value"),
                client_msg_id=client_msg_id(channel, item.external_id),
                media=payload.get("media"),
            )
        return conv.id
    finally:
        cache.delete(lock)


def process(inbound_id: int) -> str:
    """Cuerpo de la tarea. TransientError se propaga (reintento); otros errores cierran `failed`."""
    from . import outbound

    item = claim(inbound_id)
    if item is None:
        return "skipped"
    try:
        if item.kind == ChannelInbound.Kind.STATUS:
            outbound.apply_status(item)
            finish(item.id, ChannelInbound.Status.DONE)
            return "done"
        conv_id = handle_message(item)
    except TransientError:
        ChannelInbound.objects.filter(pk=item.id).update(status=ChannelInbound.Status.ACCEPTED)
        raise
    except conversations.ServiceError as exc:
        finish(item.id, ChannelInbound.Status.FAILED, error_code=exc.code)
        return "failed"
    except Exception as exc:  # error no previsto: se cierra (no se reintenta un bug) y queda en el log
        log.exception("process_channel_inbound %s: error inesperado", item.id)
        finish(item.id, ChannelInbound.Status.FAILED, error_code=type(exc).__name__)
        return "failed"
    finish(item.id, ChannelInbound.Status.DONE, conversation_id=conv_id)
    return "done"


def stale(*, now=None, limit: int = 500) -> list[int]:
    """`accepted` > 60 s (broker caído) o `processing` > 5 min (worker muerto)."""
    from django.db.models import Q

    now = now or timezone.now()
    accepted = Q(status=ChannelInbound.Status.ACCEPTED, received_at__lt=now - timedelta(seconds=STALE_AFTER_S))
    orphan = Q(status=ChannelInbound.Status.PROCESSING, started_at__lt=now - timedelta(seconds=ORPHAN_AFTER_S))
    return list(ChannelInbound.objects.filter(accepted | orphan).order_by("id").values_list("id", flat=True)[:limit])


def purge(*, days: int | None = None, batch: int = 500, now=None) -> int:
    """BR-RT-03: vacía el payload de eventos terminados antiguos, por lotes."""
    days = int(settings.INTEGRATION_PLATFORM["RETENTION_DAYS"]) if days is None else days
    cutoff = (now or timezone.now()) - timedelta(days=days)
    total = 0
    while True:
        ids = list(
            ChannelInbound.objects.filter(
                received_at__lt=cutoff, purged_at__isnull=True, status__in=ChannelInbound.FINAL
            ).values_list("id", flat=True)[:batch]
        )
        if not ids:
            return total
        total += ChannelInbound.objects.filter(id__in=ids).update(payload={}, purged_at=now or timezone.now())
