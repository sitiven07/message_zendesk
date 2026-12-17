from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import Agent

from . import assignment, presence, services
from .models import Conversation


@shared_task(ignore_result=True)
def assign_queued_conversations():
    """Disparada por eventos (escalamiento, agente disponible) y por beat cada N s."""
    # Evita tormentas: si ya hay una corrida en curso, esta se descarta.
    if not cache.add("lock:assign", "1", timeout=15):
        return 0
    try:
        return assignment.assign_batch()
    finally:
        cache.delete("lock:assign")


@shared_task(ignore_result=True)
def mark_agent_offline_if_idle(agent_id: int):
    """Tras el periodo de gracia, si el agente no tiene sockets abiertos → offline."""
    if presence.connections(agent_id) > 0:
        return
    agent = Agent.objects.select_related("user").filter(pk=agent_id).first()
    if agent and agent.status != Agent.Status.OFFLINE:
        services.set_agent_status(agent, Agent.Status.OFFLINE)


@shared_task(ignore_result=True)
def requeue_orphaned_conversations():
    """Casos asignados a agentes desconectados vuelven a la cola."""
    grace = timezone.now() - timedelta(minutes=2)
    ids = list(
        Conversation.objects.filter(
            status=Conversation.Status.ASSIGNED,
            assigned_agent__status=Agent.Status.OFFLINE,
            assigned_agent__last_seen_at__lt=grace,
        ).values_list("id", flat=True)[:200]
    )
    for conv_id in ids:
        with transaction.atomic():
            conv = services.get_conversation(conv_id, lock=True)
            if conv.status == Conversation.Status.ASSIGNED and conv.assigned_agent.status == Agent.Status.OFFLINE:
                services.escalate(
                    conv, reason="Agente desconectado: caso reasignado", level=conv.required_level, priority=1
                )
    return len(ids)


@shared_task(ignore_result=True)
def close_inactive_conversations():
    """Cierra conversaciones abandonadas en el bot o sin calificar."""
    limit = timezone.now() - timedelta(minutes=settings.SUPPORT["BOT_IDLE_CLOSE_MINUTES"])
    stale = Conversation.objects.filter(
        status__in=[Conversation.Status.BOT, Conversation.Status.RESOLVED], last_message_at__lt=limit
    ).values_list("id", flat=True)[:500]
    for conv_id in list(stale):
        with transaction.atomic():
            conv = services.get_conversation(conv_id, lock=True)
            if conv.status in (Conversation.Status.BOT, Conversation.Status.RESOLVED) and conv.last_message_at < limit:
                conv.status = Conversation.Status.CLOSED
                conv.bot_state = "done"
                conv.save(update_fields=["status", "bot_state", "updated_at"])
                services.log_event(conv, "conversation.closed", reason="inactividad")
                services.publish_conversation(conv)


@shared_task(ignore_result=True)
def escalate_stuck_conversations():
    """Barrido (beat): casos que llevan más de STUCK_ESCALATE_SECONDS esperando IA/operación → humano."""
    from .dispatch import escalate_stuck

    limit = timezone.now() - timedelta(seconds=settings.SUPPORT["STUCK_ESCALATE_SECONDS"])
    stuck = list(
        Conversation.objects.filter(
            status=Conversation.Status.BOT,
            bot_state__in=["awaiting_ai", "awaiting_operation"],
            updated_at__lt=limit,
        ).values_list("id", "bot_state")[:200]
    )
    escalated = 0
    for conv_id, state in stuck:
        escalated += escalate_stuck(
            conv_id, None, state, "Tiempo de espera agotado procesando el caso", updated_before=limit
        )
    _report_stuck(escalated)
    return escalated


def _report_stuck(escalated: int) -> None:
    """BR-AL-01: alerta `conversations.stuck` (auto-resolvable) según el resultado del barrido."""
    from apps.alerts import services as alerts

    if escalated:
        alerts.raise_alert(
            "conversations.stuck",
            severity="warning",
            source="sweep",
            message=f"{escalated} caso(s) superaron el tiempo de espera y se escalaron a humano.",
            data={"escalated": escalated},
            auto_resolvable=True,
        )
    else:
        alerts.resolve_condition("conversations.stuck", "sweep")
