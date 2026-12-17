"""
Fachada del omnicanal (AGATE-15): lo que otras apps (y U3) pueden usar.

- register(): suscribe la salida a canales al hook de mensajes públicos del núcleo.
- deliveries_for(): estado de entrega de los mensajes de una conversación (✓✓ en U3).
- create_web_channel(): canal `web` de un widget (lo usa `widgets`).
"""

from __future__ import annotations

from apps.conversations import services as conversations

from . import outbound
from .models import Channel, OutboundDelivery


def register() -> None:
    conversations.on_public_message(outbound.on_message)


def deliveries_for(conversation_id: int) -> list[dict]:
    qs = OutboundDelivery.objects.filter(conversation_id=conversation_id).order_by("id")
    return [d.as_dict() for d in qs[:500]]


def create_web_channel(name: str, *, user=None) -> Channel:
    return Channel.objects.create(kind=Channel.Kind.WEB, name=name[:80], created_by=user)


def rename_web_channel(channel: Channel, name: str) -> None:
    if channel.name != name:
        channel.name = name[:80]
        channel.save(update_fields=["name", "updated_at"])


def set_active(channel: Channel, active: bool) -> None:
    if channel.is_active != active:
        channel.is_active = active
        channel.save(update_fields=["is_active", "updated_at"])
