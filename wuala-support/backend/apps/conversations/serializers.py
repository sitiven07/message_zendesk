from rest_framework import serializers

from .models import CannedResponse, Conversation, ConversationEvent, Customer, Message


def message_dict(m: Message) -> dict:
    """Serialización rápida (sin DRF) para el camino caliente del WebSocket."""
    return {
        "id": m.id,
        "conversation_id": m.conversation_id,
        "sender_type": m.sender_type,
        "agent_name": m.agent.display_name if m.agent_id and m.agent else None,
        "body": m.body,
        "payload": m.payload or {},
        "visibility": m.visibility,
        "client_msg_id": m.client_msg_id,
        "created_at": m.created_at.isoformat(),
    }


def conversation_dict(c: Conversation, *, staff: bool = True) -> dict:
    data = {
        "id": c.id,
        "status": c.status,
        "bot_state": c.bot_state,
        "category": c.category.name if c.category_id else None,
        "topic": c.topic.name if c.topic_id else None,
        "attempts": c.attempts,
        "required_level": c.required_level,
        "assigned_agent": (
            {"id": c.assigned_agent_id, "name": c.assigned_agent.display_name} if c.assigned_agent_id else None
        ),
        "created_at": c.created_at.isoformat(),
        "last_message_at": c.last_message_at.isoformat() if c.last_message_at else None,
    }
    if staff:
        data.update(
            {
                "customer": {
                    "id": c.customer_id,
                    "name": c.customer.name,
                    "email": c.customer.email,
                    "phone": c.customer.phone,
                    "external_id": c.customer.external_id,
                },
                "priority": c.priority,
                "context": c.context,
                "escalation_reason": c.escalation_reason,
                "queued_at": c.queued_at.isoformat() if c.queued_at else None,
                "assigned_at": c.assigned_at.isoformat() if c.assigned_at else None,
                "csat": c.csat,
                # U2 (aditivo): canal de origen; null = widget sin clave.
                "channel": (
                    {"id": c.channel_id, "kind": c.channel.kind, "name": c.channel.name} if c.channel_id else None
                ),
            }
        )
    return data


def event_dict(e: ConversationEvent) -> dict:
    return {"id": e.id, "kind": e.kind, "data": e.data, "created_at": e.created_at.isoformat()}


class WidgetSessionSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    email = serializers.EmailField(required=False, allow_blank=True)
    phone = serializers.CharField(max_length=30, required=False, allow_blank=True)
    external_id = serializers.CharField(max_length=64, required=False, allow_blank=True)
    resume_token = serializers.CharField(required=False, allow_blank=True)
    # U2 (aditivo): widget instalable. Sin clave, la sesión es idéntica a la anterior (P10).
    widget_key = serializers.CharField(max_length=20, required=False, allow_blank=True)
    host_origin = serializers.CharField(max_length=300, required=False, allow_blank=True)


class IdentifySerializer(serializers.Serializer):
    """BR-WG-07: datos que pasa la página anfitriona; se guardan como NO verificados."""

    token = serializers.CharField(max_length=500)
    name = serializers.CharField(max_length=120, required=False, allow_blank=True)
    email = serializers.EmailField(max_length=254, required=False, allow_blank=True)
    external_id = serializers.CharField(max_length=64, required=False, allow_blank=True)


class CustomerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Customer
        fields = ["id", "name", "email", "phone", "external_id"]


class CannedResponseSerializer(serializers.ModelSerializer):
    class Meta:
        model = CannedResponse
        fields = ["id", "title", "shortcut", "body"]
