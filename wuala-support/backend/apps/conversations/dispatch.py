"""
Despacho resiliente de tareas asíncronas (AIN-RES-02, BR-06..BR-10).

- safe_delay():     encola una tarea; si el broker no responde, ejecuta un
                    plan B (p.ej. escalar a humano) en vez de romper la petición.
- escalate_stuck(): escala un caso que quedó esperando IA/operación, solo si el
                    caso sigue en ese mismo paso (guardia anti-stale por `seq`).
- run_resilient():  reintenta el cuerpo de una tarea (máx TASK_MAX_RETRIES con
                    backoff) y, agotados los reintentos, ejecuta el plan B.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any

from django.conf import settings
from django.db import transaction
from kombu.exceptions import KombuError

from apps.integrations.resilience import backoff_delay

log = logging.getLogger(__name__)

# Errores típicos de "broker caído / inalcanzable" al publicar.
BROKER_ERRORS: tuple[type[BaseException], ...] = (KombuError, OSError, ConnectionError, TimeoutError)


def safe_delay(task, *args, on_fail: Callable[[], Any] | None = None, **kwargs):
    try:
        return task.apply_async(args=args, kwargs=kwargs)
    except BROKER_ERRORS as exc:
        log.error("No se pudo encolar %s: %s", getattr(task, "name", task), exc, extra={"event": "broker_unavailable"})
        if on_fail is not None:
            on_fail()
        return None


def escalate_stuck(conversation_id: int, seq: int | None, state: str, reason: str, *, updated_before=None) -> bool:
    """Escala si el caso sigue en `state` (mismo `seq` y/o sin cambios desde `updated_before`)."""
    from apps.knowledge import engine

    from . import services

    with transaction.atomic():
        conv = services.get_conversation(conversation_id, lock=True)
        if conv.bot_state != state:
            return False
        if seq is not None and not engine.is_current(conv, seq, state):
            return False
        if updated_before is not None and conv.updated_at >= updated_before:
            return False
        services.bot_typing(conv, False)
        services.escalate(conv, reason=reason[:255], priority=2)
    log.warning("Caso %s escalado desde %s: %s", conversation_id, state, reason)
    return True


def run_resilient(task, fn: Callable[[], Any], *, on_exhausted: Callable[[], Any], label: str):
    """
    Ejecuta `fn`. Ante excepción reintenta con backoff; en worker real usa
    `task.retry` (libera el worker), en modo eager/llamada directa reintenta en línea.
    """
    max_retries = int(settings.SUPPORT.get("TASK_MAX_RETRIES", 2))
    base = float(settings.INTEGRATIONS.get("RETRY_BASE_SECONDS", 0.5))
    cap = float(settings.INTEGRATIONS.get("RETRY_MAX_SECONDS", 5))
    request = task.request
    inline = bool(getattr(request, "is_eager", False) or getattr(request, "called_directly", True))
    attempt = int(getattr(request, "retries", 0) or 0)
    while True:
        try:
            return fn()
        except Exception as exc:
            if attempt >= max_retries:
                log.exception("%s: reintentos agotados (%s); se escala", label, attempt)
                on_exhausted()
                return "escalated"
            delay = backoff_delay(attempt, base=base, cap=cap)
            if not inline:
                raise task.retry(exc=exc, countdown=delay, max_retries=max_retries) from exc
            log.warning("%s: reintento %s/%s en %.2fs: %s", label, attempt + 1, max_retries, delay, exc)
            time.sleep(delay)
            attempt += 1
