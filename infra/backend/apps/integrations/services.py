"""Aprobación / rechazo de correcciones propuestas (desde el panel de agentes)."""

from django.db import transaction

from apps.accounts.models import Agent
from apps.conversations import services
from apps.conversations.dispatch import safe_delay
from apps.conversations.services import ServiceError
from apps.integrations import external_triage  # noqa: F401 — re-exportado como fachada AGATE-15
from apps.integrations import wuala_client  # noqa: F401 — re-exportado como fachada AGATE-15

from . import handlers
from .models import Correction
from .tasks import execute_correction, publish_correction


def _load(correction_id, agent: Agent) -> Correction:
    c = Correction.objects.select_for_update().filter(pk=correction_id).first()
    if c is None:
        raise ServiceError("not_found", "Corrección no encontrada")
    conv = services.get_conversation(c.conversation_id)
    if not agent.is_supervisor and conv.assigned_agent_id != agent.id:
        raise ServiceError("forbidden", "Solo el agente asignado puede decidir esta corrección")
    if c.status != Correction.Status.PROPOSED:
        raise ServiceError("invalid_state", "La corrección ya fue decidida")
    return c


@transaction.atomic
def approve(correction_id, agent: Agent) -> Correction:
    c = _load(correction_id, agent)
    c.status = Correction.Status.APPROVED
    c.decided_by = agent
    c.save(update_fields=["status", "decided_by"])
    publish_correction(c)
    transaction.on_commit(lambda: safe_delay(execute_correction, c.id, on_fail=lambda: _back_to_proposed(c.id)))
    return c


@transaction.atomic
def reject(correction_id, agent: Agent, reason: str = "") -> Correction:
    c = _load(correction_id, agent)
    c.status = Correction.Status.REJECTED
    c.decided_by = agent
    c.error = reason[:1000]
    c.save(update_fields=["status", "decided_by", "error"])
    publish_correction(c)
    conv = services.get_conversation(c.conversation_id)
    services.post_internal_note(
        conv, f"Corrección «{c.rule_name}» rechazada por {agent.display_name}. {reason}".strip()
    )
    transaction.on_commit(lambda: handlers.correction_finished(c))  # amendment-1: contratos
    return c


def _back_to_proposed(correction_id: int) -> None:
    """Broker caído al aprobar: la corrección vuelve a 'pendiente' para reintentar luego."""
    with transaction.atomic():
        c = Correction.objects.select_for_update().get(pk=correction_id)
        if c.status != Correction.Status.APPROVED:
            return
        c.status = Correction.Status.PROPOSED
        c.decided_by = None
        c.save(update_fields=["status", "decided_by"])
        publish_correction(c)
        conv = services.get_conversation(c.conversation_id)
        services.post_internal_note(
            conv, f"⚠️ No se pudo encolar la corrección «{c.rule_name}» (servicio no disponible). Apruébala de nuevo."
        )


# ------------------------------------------------------------ amendment-1 (U1): fachada
# Otras apps (contratos) usan la bandeja de entrada solo por aquí (AGATE-15).
from .handlers import (  # noqa: E402
    Pending,
    PermanentError,
    on_correction_finished,
    open_integration_case,
    register,
)
from .inbox import finish as finish_inbound  # noqa: E402

__all__ = [
    "Pending",
    "PermanentError",
    "approve",
    "finish_inbound",
    "on_correction_finished",
    "open_integration_case",
    "register",
    "reject",
]
