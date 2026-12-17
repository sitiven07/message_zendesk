"""U2 — cambios aditivos del núcleo: hook de mensajes públicos, hilos, cliente e identidad."""

import pytest

from apps.conversations import services
from apps.conversations.models import Conversation, Customer
from apps.knowledge import engine
from apps.omnichannel.models import Channel

from .conftest import bot_texts


@pytest.fixture
def channel(db):
    return Channel.objects.create(kind="web", name="Widget")


@pytest.fixture
def seen(monkeypatch):
    calls = []
    monkeypatch.setattr(services, "_PUBLIC_MESSAGE_HOOKS", [lambda m: calls.append((m.sender_type, m.body))])
    return calls


def test_hook_fires_only_for_new_public_bot_or_agent_messages(
    seeded, channel, agent, seen, django_capture_on_commit_callbacks
):
    conv = services.open_conversation(name="Ana", channel=channel, start_bot=False)
    with django_capture_on_commit_callbacks(execute=True):
        services.post_customer_message(conv.id, body="hola", client_msg_id="c1")
        services.post_customer_message(conv.id, body="hola", client_msg_id="c1")  # reintento
        services.post_internal_note(conv, "nota")
        services.post_agent_message(conv.id, agent, body="interna", internal=True)
        services.post_agent_message(conv.id, agent, body="pública", client_msg_id="a1")
        services.post_agent_message(conv.id, agent, body="pública", client_msg_id="a1")  # reintento
    senders = [s for s, _ in seen]
    assert "customer" not in senders and "system" not in senders
    assert senders.count("agent") == 1 and senders.count("bot") >= 2  # saludo + menú


def test_hook_not_fired_without_channel_and_errors_are_contained(
    seeded, monkeypatch, django_capture_on_commit_callbacks
):
    def boom(msg):
        raise RuntimeError("hook roto")

    monkeypatch.setattr(services, "_PUBLIC_MESSAGE_HOOKS", [boom])
    channel = Channel.objects.create(kind="web", name="W2")
    with django_capture_on_commit_callbacks(execute=True):
        legacy = services.open_conversation(name="Sin canal")
        conv = services.open_conversation(name="Con canal", channel=channel)
    assert legacy.messages.count() >= 2 and conv.messages.count() >= 2  # el hook roto no rompe nada


def test_register_hook_is_idempotent(monkeypatch):
    monkeypatch.setattr(services, "_PUBLIC_MESSAGE_HOOKS", [])
    fn = lambda m: None  # noqa: E731
    services.on_public_message(fn)
    services.on_public_message(fn)
    assert [fn] == services._PUBLIC_MESSAGE_HOOKS


def test_find_thread_conversation_rules(seeded, channel):
    assert services.find_thread_conversation(channel.id, "t1") is None
    conv = services.open_conversation(name="A", channel=channel, external_thread_id="t1", start_bot=False)
    assert services.find_thread_conversation(channel.id, "t1").id == conv.id
    Conversation.objects.filter(pk=conv.pk).update(status="resolved", bot_state="csat")
    assert services.find_thread_conversation(channel.id, "t1").id == conv.id
    Conversation.objects.filter(pk=conv.pk).update(status="resolved", bot_state="done")
    assert services.find_thread_conversation(channel.id, "t1") is None
    Conversation.objects.filter(pk=conv.pk).update(status="closed")
    assert services.find_thread_conversation(channel.id, "t1") is None


def test_customer_reuse_and_legacy_signature(seeded, channel):
    first = services.open_conversation(name="A", external_id="whatsapp:1:573", channel=channel)
    found = services.find_customer("whatsapp:1:573")
    second = services.open_conversation(name="ignorado", customer=found, channel=channel)
    assert second.customer_id == first.customer_id and Customer.objects.count() == 1
    assert services.find_customer("") is None
    legacy = services.open_conversation(name="Pedro Pérez")
    assert legacy.channel_id is None and legacy.external_thread_id == ""
    assert bot_texts(legacy)[0].startswith("¡Hola Pedro!")


def test_update_customer_identity_marks_unverified(seeded, channel):
    conv = services.open_conversation(name="Visitante", channel=channel)
    customer = services.update_customer_identity(conv.id, name="Laura", email="l@x.co", external_id="W-1")
    conv.refresh_from_db()
    assert customer.name == "Laura" and customer.email == "l@x.co" and customer.external_id == "W-1"
    assert conv.context["identity_verified"] is False
    assert conv.events.filter(kind="customer.identified").count() == 1
    services.update_customer_identity(conv.id, name="Laura")  # sin cambios: no registra otro evento
    assert conv.events.filter(kind="customer.identified").count() == 1


def test_start_state_greets_and_media_in_waiting_state(seeded, channel):
    conv = services.open_conversation(name="Laura Gómez", channel=channel, start_bot=False)
    services.post_customer_message(conv.id, body="buenas")
    conv.refresh_from_db()
    assert bot_texts(conv)[0].startswith("¡Hola Laura!") and conv.bot_state == "main_menu"
    Conversation.objects.filter(pk=conv.pk).update(bot_state="awaiting_ai")
    conv.refresh_from_db()
    services.post_customer_message(conv.id, body="📷 Imagen recibida", media={"type": "image"})
    assert bot_texts(conv)[-1] == "Por ahora solo puedo leer texto 🙏. Sigo revisando tu caso ⏳"


def test_media_without_previous_options_shows_menu(seeded, channel):
    conv = services.open_conversation(name="Laura", channel=channel, start_bot=False)
    Conversation.objects.filter(pk=conv.pk).update(bot_state="main_menu")
    conv.refresh_from_db()
    engine.reprompt_text_only(conv)
    texts = bot_texts(conv)
    assert texts[0] == "Por ahora solo puedo leer texto 🙏." and "Elige una opción" in texts[1]


def test_conversation_dict_exposes_channel(seeded, channel):
    from apps.conversations.serializers import conversation_dict

    conv = services.open_conversation(name="A", channel=channel)
    assert conversation_dict(conv)["channel"] == {"id": channel.id, "kind": "web", "name": "Widget"}
    assert conversation_dict(services.open_conversation(name="B"))["channel"] is None
