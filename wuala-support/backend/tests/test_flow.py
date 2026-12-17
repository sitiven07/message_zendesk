"""Recorridos completos del diagrama 'Base de conocimiento nivel 1'."""

import pytest

from apps.conversations import services
from apps.conversations.models import Conversation
from apps.integrations import services as corrections
from apps.integrations.models import Correction

from .conftest import bot_texts, say

pytestmark = pytest.mark.django_db(transaction=True)


def open_conv():
    return services.open_conversation(name="Juan Prueba", email="j@test.co")


def test_welcome_and_main_menu(seeded):
    conv = open_conv()
    msgs = list(conv.messages.order_by("id"))
    assert "Bienvenido" in msgs[0].body
    labels = [o["label"] for o in msgs[1].payload["options"]]
    assert labels == ["1. Técnica", "2. Operativa", "3. Legal", "4. Financiera", "5. Información"]
    assert conv.bot_state == "main_menu"


def test_kb_topic_resolved_then_csat(seeded):
    conv = open_conv()
    say(conv, "Técnica", "cat:tecnica")
    assert conv.bot_state == "topic_menu" and conv.category.code == "tecnica"
    say(conv, "2")  # Cobertura internet por número
    assert conv.bot_state == "ask_resolved"
    last = conv.messages.filter(sender_type="bot").order_by("-id")[1]
    assert "Wi-Fi" in last.body and last.payload["source"]["title"]
    say(conv, "sí")
    assert conv.status == Conversation.Status.RESOLVED and conv.bot_state == "csat"
    say(conv, "5 estrellas", "csat:5")
    assert conv.status == Conversation.Status.CLOSED and conv.csat == 5


def test_first_no_returns_to_option_second_no_escalates_and_assigns(seeded, agent):
    conv = open_conv()
    say(conv, "Legal", "cat:legal")
    say(conv, "Términos y condiciones", "topic:terminos-condiciones")
    say(conv, "No", "no")  # primera vez → vuelve a la Opción 3
    assert conv.status == Conversation.Status.BOT and conv.bot_state == "topic_menu"
    assert conv.category.code == "legal" and conv.attempts == 1
    say(conv, "1")
    say(conv, "no")  # segunda vez → escala a tercer nivel
    assert conv.attempts == 2
    assert conv.required_level == 3
    # la asignación automática (Celery) lo entregó al agente en línea
    assert conv.status == Conversation.Status.ASSIGNED and conv.assigned_agent == agent


def test_escalation_waits_when_no_agent_online(seeded):
    conv = open_conv()
    say(conv, "quiero hablar con un asesor", "nav:human")
    assert conv.status == Conversation.Status.QUEUED and conv.assigned_agent is None


def test_cancel_order_auto_correction(seeded):
    conv = open_conv()
    say(conv, "2")
    say(conv, "Cancelación de pedido", "topic:cancelacion-pedido")
    assert conv.bot_state == "collect_order"
    say(conv, "wu-1235")  # impar → sin gestión del wualer → corrección automática
    assert conv.bot_state == "ask_resolved"
    c = Correction.objects.get(conversation=conv)
    assert c.status == Correction.Status.EXECUTED and c.operation_id == "cancelOrder"
    assert c.params == {"orderId": "WU-1235"} and c.response["status"] == "cancelled"
    assert any("fue cancelado" in t for t in bot_texts(conv))
    steps = [e.data.get("step") for e in conv.events.filter(kind="integration.step")]
    assert steps == ["getOrder", "getGrillaManagement", "cancelOrder"]


def test_cancel_with_wualer_management_requires_approval(seeded, agent):
    conv = open_conv()
    say(conv, "2")
    say(conv, "1")
    say(conv, "WU-1234")  # par → la grilla indica gestión → requiere aprobación
    c = Correction.objects.get(conversation=conv)
    assert c.status == Correction.Status.PROPOSED
    assert conv.status == Conversation.Status.ASSIGNED and conv.assigned_agent == agent
    corrections.approve(c.id, agent)
    c.refresh_from_db()
    assert c.status == Correction.Status.EXECUTED and c.decided_by == agent
    assert any("después de validarlo" in t for t in bot_texts(conv))
    with pytest.raises(services.ServiceError):
        corrections.approve(c.id, agent)  # no se ejecuta dos veces


def test_change_slot_collects_slot(seeded):
    conv = open_conv()
    say(conv, "2")
    say(conv, "Cambio de franja horaria", "topic:cambio-franja")
    say(conv, "WU-7771")
    assert conv.bot_state == "collect_slot"
    say(conv, "Tarde", "slot:afternoon")
    c = Correction.objects.get(conversation=conv)
    assert c.operation_id == "changeOrderSlot" and c.body == {"slot": "afternoon"}


def test_same_slot_rule_only_replies(seeded):
    conv = open_conv()
    say(conv, "2")
    say(conv, "2")
    say(conv, "WU-7771")
    say(conv, "mañana", "slot:morning")  # el mock tiene el pedido en "morning"
    assert not Correction.objects.filter(conversation=conv).exists()
    assert any("ya está en esa franja" in t for t in bot_texts(conv))


def test_finish_with_technical_issue_redirects_to_option_1(seeded):
    conv = open_conv()
    say(conv, "2")
    say(conv, "3")
    say(conv, "WT-5557")
    assert conv.bot_state == "topic_menu" and conv.category.code == "tecnica"


def test_finish_dates_outdated_auto(seeded):
    conv = open_conv()
    say(conv, "2")
    say(conv, "3")
    say(conv, "WU-5552")
    c = Correction.objects.get(conversation=conv)
    assert c.operation_id == "updateOrderDates" and c.status == Correction.Status.EXECUTED


def test_order_not_found_replies(seeded):
    conv = open_conv()
    say(conv, "2")
    say(conv, "1")
    say(conv, "X-9999")
    assert conv.bot_state == "ask_resolved"
    assert any("No encontré el pedido X-9999" in t for t in bot_texts(conv))


def test_api_down_escalates(seeded):
    conv = open_conv()
    say(conv, "2")
    say(conv, "1")
    say(conv, "ERR-1001")
    assert conv.status == Conversation.Status.QUEUED
    assert "Falla consultando Wuala" in conv.escalation_reason


def test_client_msg_id_is_idempotent(seeded):
    conv = open_conv()
    say(conv, "1", client_msg_id="abc")
    n = conv.messages.count()
    say(conv, "1", client_msg_id="abc")
    assert conv.messages.count() == n


def test_agent_reply_resolve_and_transfer(seeded, agent):
    from django.contrib.auth import get_user_model

    from apps.accounts.models import Agent

    conv = open_conv()
    say(conv, "asesor")
    conv.refresh_from_db()
    assert conv.assigned_agent == agent
    services.post_agent_message(conv.id, agent, body="Hola, te ayudo")
    services.post_agent_message(conv.id, agent, body="nota", internal=True)
    other = Agent.objects.create(user=get_user_model().objects.create_user("carlos"), level=3, status="online")
    with pytest.raises(services.ServiceError):
        services.post_agent_message(conv.id, other, body="no es mío")
    services.transfer(conv.id, agent, to_agent_id=other.id, note="te lo paso")
    conv.refresh_from_db()
    assert conv.assigned_agent == other
    services.resolve(conv.id, other)
    conv.refresh_from_db()
    assert conv.status == Conversation.Status.RESOLVED and conv.bot_state == "csat"
