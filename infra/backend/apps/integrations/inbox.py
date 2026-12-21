"""
Bandeja de entrada transaccional (P-RES-04, BR-PR-01..04, BR-RT-01).

Efecto una sola vez sobre una cola at-least-once:
  - `claim` toma el pedido con `select_for_update(skip_locked)` y lo pasa a `processing`;
  - `finish` lo cierra (done/failed) y encola el callback tras el commit;
  - `defer` lo deja `processing` esperando aprobación (no cuenta para la saturación).
"""

from __future__ import annotations

import logging
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import InboundRequest

log = logging.getLogger(__name__)

STALE_AFTER_S = 60
ORPHAN_AFTER_S = 300


def claim(request_id: int) -> InboundRequest | None:
    """Toma el pedido para procesarlo; None si ya terminó, espera aprobación o está tomado."""
    with transaction.atomic():
        req = (
            InboundRequest.objects.select_for_update(skip_locked=True, of=("self",))
            .select_related("integration")
            .filter(pk=request_id)
            .first()
        )
        if req is None or req.is_final or req.awaiting_approval:
            return None
        req.status = InboundRequest.Status.PROCESSING
        req.attempts += 1
        req.started_at = req.started_at or timezone.now()
        req.save(update_fields=["status", "attempts", "started_at"])
    return req


def _enqueue_callback(request_id: int) -> None:
    from apps.conversations.dispatch import safe_delay

    from .tasks import deliver_callback

    safe_delay(deliver_callback, request_id, queue="callbacks")


def finish(
    request_id: int, *, status: str, result: dict | None = None, error_code: str = "", error: str = ""
) -> InboundRequest | None:
    """Cierra el pedido una sola vez (idempotente) y dispara su callback si lo tiene."""
    with transaction.atomic():
        req = InboundRequest.objects.select_for_update(of=("self",)).filter(pk=request_id).first()
        if req is None or req.is_final:
            return req
        req.status = status
        req.result = result or {}
        req.error_code = error_code[:40]
        req.error = error[:1000]
        req.awaiting_approval = False
        req.finished_at = timezone.now()
        fields = ["status", "result", "error_code", "error", "awaiting_approval", "finished_at"]
        if req.callback_url:
            req.callback_status = InboundRequest.CallbackStatus.PENDING
            fields.append("callback_status")
            transaction.on_commit(lambda: _enqueue_callback(req.id))
        req.save(update_fields=fields)
    log.info("pedido %s terminado: %s %s", req.public_id, status, error_code)
    return req


def defer(request_id: int, result: dict) -> None:
    """BR-EX-03: queda `processing` con el resultado parcial y fuera del conteo de saturación."""
    InboundRequest.objects.filter(pk=request_id).update(result=result, awaiting_approval=True)


def stale_accepted(*, now=None, limit: int = 500) -> list[int]:
    """
    Pedidos a reencolar (BR-WH-11 y caso límite del modelo lógico):
      - `accepted` con más de 60 s (el broker falló al encolar o se perdió el mensaje);
      - `processing` sin terminar tras 5 min y sin esperar aprobación (el worker murió).
    """
    from django.db.models import Q

    now = now or timezone.now()
    accepted = Q(status=InboundRequest.Status.ACCEPTED, received_at__lt=now - timedelta(seconds=STALE_AFTER_S))
    orphan = Q(
        status=InboundRequest.Status.PROCESSING,
        awaiting_approval=False,
        started_at__lt=now - timedelta(seconds=ORPHAN_AFTER_S),
    )
    return list(InboundRequest.objects.filter(accepted | orphan).order_by("id").values_list("id", flat=True)[:limit])


def purge(*, days: int | None = None, batch: int = 500, now=None) -> int:
    """BR-RT-01: vacía payload/result de pedidos terminados antiguos, por lotes con update()."""
    days = int(settings.INTEGRATION_PLATFORM["RETENTION_DAYS"]) if days is None else days
    now = now or timezone.now()
    cutoff = now - timedelta(days=days)
    total = 0
    while True:
        ids = list(
            InboundRequest.objects.filter(
                received_at__lt=cutoff,
                purged_at__isnull=True,
                status__in=(InboundRequest.Status.DONE, InboundRequest.Status.FAILED),
            ).values_list("id", flat=True)[:batch]
        )
        if not ids:
            return total
        total += InboundRequest.objects.filter(id__in=ids).update(payload={}, result={}, error="", purged_at=now)


def reset_for_reprocess(public_id) -> InboundRequest:
    """Vuelve a `accepted` un pedido `failed` (comando de operación). Nunca toca `done`."""
    with transaction.atomic():
        req = InboundRequest.objects.select_for_update().get(public_id=public_id)
        if req.status != InboundRequest.Status.FAILED:
            raise ValueError(f"Solo se reprocesa un pedido failed (está {req.status}).")
        if req.purged_at is not None:
            raise ValueError("El pedido fue purgado: ya no tiene payload.")
        req.status = InboundRequest.Status.ACCEPTED
        req.error_code = ""
        req.error = ""
        req.finished_at = None
        req.callback_status = InboundRequest.CallbackStatus.NONE
        req.callback_attempts = 0
        req.save(update_fields=["status", "error_code", "error", "finished_at", "callback_status", "callback_attempts"])
    return req
