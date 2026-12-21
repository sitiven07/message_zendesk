"""
Enrutamiento de la cola humana (round-robin por menor carga).

Seguro ante concurrencia: varias réplicas del worker pueden correrlo a la vez
gracias a `SELECT ... FOR UPDATE SKIP LOCKED` (Postgres) sobre conversaciones
y agentes.
"""

from django.db import transaction
from django.db.models import Count, Q

from apps.accounts.models import Agent

from . import services
from .models import Conversation


def _eligible_agents(conv: Conversation, load: dict[int, int]) -> list[Agent]:
    qs = Agent.objects.filter(status=Agent.Status.ONLINE, level__gte=conv.required_level)
    if conv.category_id:
        qs = qs.filter(
            Q(id__in=Agent.objects.filter(categories=conv.category_id).values("id"))
            | ~Q(id__in=Agent.objects.filter(categories__isnull=False).values("id"))
        )
    agents = [a for a in qs.select_related("user") if load.get(a.id, 0) < a.max_concurrent]
    # Menor carga primero; empate → el que lleva más tiempo sin recibir caso.
    agents.sort(key=lambda a: (load.get(a.id, 0), a.last_assigned_at.timestamp() if a.last_assigned_at else 0))
    return agents


def assign_batch(limit: int = 50) -> int:
    assigned = 0
    with transaction.atomic():
        convs = list(
            Conversation.objects.select_for_update(skip_locked=True, of=("self",))
            .select_related(*services.CONV_RELATED)
            .filter(status=Conversation.Status.QUEUED)
            .order_by("priority", "queued_at")[:limit]
        )
        if not convs:
            return 0
        load = dict(
            Conversation.objects.filter(status=Conversation.Status.ASSIGNED, assigned_agent__isnull=False)
            .values_list("assigned_agent")
            .annotate(n=Count("id"))
        )
        for conv in convs:
            candidates = _eligible_agents(conv, load)
            if not candidates:
                continue
            agent = candidates[0]
            services.assign(conv, agent, auto=True)
            load[agent.id] = load.get(agent.id, 0) + 1
            assigned += 1
    return assigned
