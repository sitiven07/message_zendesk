"""
Tareas del omnicanal (rutas en CELERY_TASK_ROUTES, AGATE-17).

process_channel_inbound (ingest):  procesa un evento de Meta. Es idempotente: `claim` con
                                   skip_locked y `client_msg_id` derivado del id de Meta.
deliver_message (callbacks):       entrega en orden las pendientes de una conversación. Es
                                   idempotente: solo toma entregas `pending` y bajo candado.
requeue_stale_channel_inbound:     reencola eventos `accepted` viejos o huérfanos.
purge_channel_data (default):      retención de la bandeja (BR-RT-03).
"""

from __future__ import annotations

import logging

from celery import shared_task
from django.conf import settings

from apps.conversations.dispatch import run_resilient

log = logging.getLogger(__name__)


def _cfg(key: str):
    return settings.CHANNELS_PLATFORM[key]


def _inbound_exhausted(inbound_id: int) -> None:
    from . import inbound
    from .models import ChannelInbound

    inbound.finish(inbound_id, ChannelInbound.Status.FAILED, error_code="retries_exhausted")


@shared_task(bind=True, max_retries=3)
def process_channel_inbound(self, inbound_id: int):
    from apps.integrations.resilience import TransientError

    from . import inbound

    return run_resilient(
        self,
        lambda: inbound.process(inbound_id),
        on_exhausted=lambda: _inbound_exhausted(inbound_id),
        label=f"process_channel_inbound id={inbound_id}",
        retries=int(_cfg("PROCESS_RETRIES")),
        base=float(_cfg("PROCESS_RETRY_BASE_S")),
        cap=float(_cfg("PROCESS_RETRY_CAP_S")),
        retry_on=(TransientError,),
    )


@shared_task(bind=True, max_retries=5)
def deliver_message(self, conversation_id: int):
    from apps.integrations.resilience import CircuitOpen, TransientError

    from . import outbound

    return run_resilient(
        self,
        lambda: outbound.deliver(conversation_id),
        on_exhausted=lambda: outbound.exhausted(conversation_id),
        label=f"deliver_message conv={conversation_id}",
        retries=int(_cfg("SEND_RETRIES")),
        base=float(_cfg("SEND_RETRY_BASE_S")),
        cap=float(_cfg("SEND_RETRY_CAP_S")),
        retry_on=(TransientError, CircuitOpen),
    )


@shared_task
def requeue_stale_channel_inbound() -> int:
    from . import inbound, ingest

    ids = inbound.stale()
    sent = sum(1 for inbound_id in ids if ingest.enqueue(inbound_id))
    if ids:
        log.info("requeue_stale_channel_inbound: %s reencolados de %s", sent, len(ids))
    return sent


@shared_task
def purge_channel_data() -> int:
    from . import inbound

    return inbound.purge()
