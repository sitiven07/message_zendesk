"""
Despacho resiliente de tareas asíncronas (AIN-RES-02, BR-06..BR-10).

- safe_delay():     encola una tarea; si el broker no responde, ejecuta un
                    plan B (p.ej. escalar a humano) en vez de romper la petición.
- escalate_stuck(): escala un caso que quedó esperando IA/operación, solo si el
                    caso sigue en ese mismo paso (guardia anti-stale por `seq`).
- run_resilient():  reintenta el cuerpo de una tarea (máx TASK_MAX_RETRIES con
                    backoff) y, agotados los reintentos, ejecuta el plan B.
- on_broker_down() / on_broker_up(): hooks (p. ej. alertas) sin que este módulo
                    dependa de quien los registra (inversión de dependencia, AD-02).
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

_DOWN_HOOKS: list[Callable[[str, BaseException], None]] = []
_UP_HOOKS: list[Callable[[], None]] = []
_broker_down = False  # por proceso: O(1) en el camino feliz (solo se mira una bandera)


def on_broker_down(hook: Callable[[str, BaseException], None]) -> None:
    if hook not in _DOWN_HOOKS:
        _DOWN_HOOKS.append(hook)


def on_broker_up(hook: Callable[[], None]) -> None:
    if hook not in _UP_HOOKS:
        _UP_HOOKS.append(hook)


def _fire(hooks, *args) -> None:
    for hook in list(hooks):
        try:
            hook(*args)
        except Exception:  # noqa: BLE001 - un hook nunca rompe el encolado
            log.exception("Hook de broker falló")


def safe_delay(task, *args, on_fail: Callable[[], Any] | None = None, queue: str | None = None, **kwargs):
    global _broker_down
    options = {"queue": queue} if queue else {}
    try:
        result = task.apply_async(args=args, kwargs=kwargs, **options)
    except BROKER_ERRORS as exc:
        name = getattr(task, "name", str(task))
        log.error("No se pudo encolar %s: %s", name, exc, extra={"event": "broker_unavailable"})
        _broker_down = True
        _fire(_DOWN_HOOKS, name, exc)
        if on_fail is not None:
            on_fail()
        return None
    if _broker_down:
        _broker_down = False
        _fire(_UP_HOOKS)
    return result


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


def run_resilient(
    task,
    fn: Callable[[], Any],
    *,
    on_exhausted: Callable[[], Any],
    label: str,
    retries: int | None = None,
    base: float | None = None,
    cap: float | None = None,
    retry_on: tuple[type[BaseException], ...] = (Exception,),
):
    """
    Ejecuta `fn`. Ante excepción reintenta con backoff (full jitter); en worker real usa
    `task.retry` (libera el worker), en modo eager/llamada directa reintenta en línea.
    `retry_on` acota qué errores se reintentan: el resto se propaga sin reintento.
    """
    max_retries = int(settings.SUPPORT.get("TASK_MAX_RETRIES", 2)) if retries is None else retries
    base = float(settings.INTEGRATIONS.get("RETRY_BASE_SECONDS", 0.5)) if base is None else base
    cap = float(settings.INTEGRATIONS.get("RETRY_MAX_SECONDS", 5)) if cap is None else cap
    request = task.request
    inline = bool(getattr(request, "is_eager", False) or getattr(request, "called_directly", True))
    attempt = int(getattr(request, "retries", 0) or 0)
    while True:
        try:
            return fn()
        except retry_on as exc:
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
