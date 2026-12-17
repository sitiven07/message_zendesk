"""
Suscripciones de alertas a eventos de infraestructura (AD-02: inversión de dependencia).

`resilience` y `dispatch` no conocen a `alerts`: exponen hooks y este módulo se
registra en `AlertsConfig.ready()`. Una guarda por hilo evita reentradas (p. ej.
encolar a Slack con el broker caído dispararía de nuevo el hook de broker).
"""

from __future__ import annotations

import logging
import threading

log = logging.getLogger(__name__)
_guard = threading.local()


def _guarded(fn):
    def wrapper(*args):
        if getattr(_guard, "active", False):
            return None
        _guard.active = True
        try:
            return fn(*args)
        except Exception:  # noqa: BLE001 - una alerta nunca rompe la operación que la dispara
            log.exception("No se pudo registrar la alerta (%s)", fn.__name__)
            return None
        finally:
            _guard.active = False

    return wrapper


@_guarded
def breaker_opened(provider: str) -> None:
    from .services import raise_alert

    raise_alert(
        "circuit.open",
        severity="critical",
        source=provider,
        message=f"Circuito abierto: el proveedor «{provider}» no responde; las llamadas se cortan sin esperar.",
        auto_resolvable=True,
    )


@_guarded
def breaker_closed(provider: str) -> None:
    from .services import resolve_condition

    resolve_condition("circuit.open", provider)


@_guarded
def broker_down(task_name: str, exc: BaseException) -> None:
    from .services import raise_alert

    raise_alert(
        "broker.down",
        severity="critical",
        source="broker",
        message="No se pudo encolar en el broker; los pedidos quedan aceptados y se reencolarán.",
        data={"task": task_name, "error": type(exc).__name__},
        auto_resolvable=True,
    )


@_guarded
def broker_up() -> None:
    from .services import resolve_condition

    resolve_condition("broker.down", "broker")


def register() -> None:
    from apps.conversations import dispatch
    from apps.integrations import resilience

    resilience.on_breaker_open(breaker_opened)
    resilience.on_breaker_close(breaker_closed)
    dispatch.on_broker_down(broker_down)
    dispatch.on_broker_up(broker_up)
