"""
Publicación de eventos en tiempo real sobre la capa de canales (Redis).

Reglas:
- Todo evento se publica *después* del commit (transaction.on_commit), así un
  cliente nunca ve datos que luego se revierten.
- Cada conversación tiene dos grupos: `public` (cliente + agentes) y `staff`
  (solo agentes: notas internas, línea de tiempo de integraciones).
"""

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.db import transaction

AGENTS_GROUP = "agents"


def conv_public_group(conversation_id) -> str:
    return f"conv.{conversation_id}.public"


def conv_staff_group(conversation_id) -> str:
    return f"conv.{conversation_id}.staff"


def agent_group(agent_id) -> str:
    return f"agent.{agent_id}"


def _send(group: str, event: str, data: dict, **extra):
    layer = get_channel_layer()
    if layer is None:
        return
    async_to_sync(layer.group_send)(group, {"type": "event", "event": event, "data": data, **extra})


def publish(group: str, event: str, data: dict, **extra):
    """Publica al confirmar la transacción actual (o de inmediato si no hay)."""
    transaction.on_commit(lambda: _send(group, event, data, **extra))


def publish_now(group: str, event: str, data: dict, **extra):
    """Eventos efímeros (typing) que no dependen de la BD."""
    _send(group, event, data, **extra)
