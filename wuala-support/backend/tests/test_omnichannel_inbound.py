"""U2 — webhook de Meta: verificación, firma, saturación, bandeja con efecto único e hilos."""

import json
from datetime import timedelta

import pytest
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from apps.alerts.models import Alert
from apps.conversations.models import Conversation, Customer, Message
from apps.omnichannel import inbound, ingest, tasks
from apps.omnichannel.adapters.base import sign_meta
from apps.omnichannel.models import Channel, ChannelInbound

URL = "/api/v1/channels/{kind}/webhook/"


@pytest.fixture
def wa(seeded, monkeypatch):
    monkeypatch.setenv("WA_TOKEN_T", "tok")
    monkeypatch.setenv("WA_SECRET_T", "app-secret")
    monkeypatch.setenv("WA_VERIFY_T", "verify-me")
    return Channel.objects.create(
        kind="whatsapp",
        name="WhatsApp Ventas",
        external_id="PN1",
        token_env="WA_TOKEN_T",
        app_secret_env="WA_SECRET_T",
        verify_token_env="WA_VERIFY_T",
    )


@pytest.fixture
def fb(seeded, monkeypatch):
    monkeypatch.setenv("FB_TOKEN_T", "tok")
    monkeypatch.setenv("FB_SECRET_T", "fb-secret")
    monkeypatch.setenv("FB_VERIFY_T", "fb-verify")
    return Channel.objects.create(
        kind="messenger",
        name="Página Wuala",
        external_id="PG1",
        token_env="FB_TOKEN_T",
        app_secret_env="FB_SECRET_T",
        verify_token_env="FB_VERIFY_T",
    )


def wa_doc(*messages, statuses=(), phone_id="PN1", name="Laura"):
    value = {
        "metadata": {"phone_number_id": phone_id},
        "contacts": [{"wa_id": "573001", "profile": {"name": name}}],
        "messages": list(messages),
        "statuses": list(statuses),
    }
    return {"object": "whatsapp_business_account", "entry": [{"changes": [{"field": "messages", "value": value}]}]}


def text(mid, body, sender="573001"):
    return {"from": sender, "id": mid, "type": "text", "text": {"body": body}}


def post(doc, *, secret="app-secret", kind="whatsapp", signature=None):
    body = json.dumps(doc).encode()
    sig = signature if signature is not None else sign_meta(secret, body)
    return APIClient().post(
        URL.format(kind=kind), data=body, content_type="application/json", HTTP_X_HUB_SIGNATURE_256=sig
    )


@pytest.fixture
def send(django_capture_on_commit_callbacks):
    def _send(doc, **kw):
        with django_capture_on_commit_callbacks(execute=True):
            return post(doc, **kw)

    return _send


# ------------------------------------------------------------------ BR-IN-01 verificación
def test_verify_challenge(wa):
    client = APIClient()
    ok = client.get(
        URL.format(kind="whatsapp"), {"hub.mode": "subscribe", "hub.verify_token": "verify-me", "hub.challenge": "42"}
    )
    assert ok.status_code == 200 and ok.content == b"42" and ok["Content-Type"].startswith("text/plain")
    bad = client.get(
        URL.format(kind="whatsapp"), {"hub.mode": "subscribe", "hub.verify_token": "nope", "hub.challenge": "42"}
    )
    assert bad.status_code == 403 and bad.json()["error"]["code"] == "forbidden"
    missing = client.get(URL.format(kind="whatsapp"), {"hub.mode": "unsubscribe"})
    assert missing.status_code == 403
    web = client.get(URL.format(kind="web"), {"hub.mode": "subscribe"})
    assert web.status_code == 404 and web.json()["error"]["code"] == "unsupported_channel"


# ------------------------------------------------------------------ BR-IN-02/03/05
def test_bad_signature_is_rejected_with_alert(wa):
    resp = post(wa_doc(text("wamid.1", "hola")), secret="otro")
    assert resp.status_code == 401 and resp.json()["error"]["code"] == "bad_signature"
    assert Alert.objects.filter(kind="channel.signature_invalid", source=f"channel:{wa.id}").exists()
    assert not ChannelInbound.objects.exists()
    assert post(wa_doc(text("wamid.1", "hola")), signature="").status_code == 401


def test_unknown_or_inactive_channel_is_ignored_with_200(wa):
    resp = post(wa_doc(text("wamid.1", "hola"), phone_id="OTRO"))
    assert resp.status_code == 200 and resp.json() == {"accepted": 0}
    wa.is_active = False
    wa.save()
    assert post(wa_doc(text("wamid.2", "hola"))).json() == {"accepted": 0}
    assert not ChannelInbound.objects.exists()


def test_invalid_json_too_large_and_overloaded(wa, settings):
    client = APIClient()
    bad = client.post(URL.format(kind="whatsapp"), data=b"[1]", content_type="application/json")
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "invalid_envelope"
    settings.CHANNELS_PLATFORM = {**settings.CHANNELS_PLATFORM, "INBOUND_MAX_BYTES": 10}
    assert post(wa_doc(text("wamid.1", "hola"))).status_code == 413
    settings.CHANNELS_PLATFORM = {**settings.CHANNELS_PLATFORM, "INBOUND_MAX_BYTES": 262144, "INBOUND_MAX_PENDING": 0}
    ChannelInbound.objects.create(channel=wa, external_id="x", kind="message", thread_id="1")
    cache.delete(ingest.PENDING_KEY)
    full = post(wa_doc(text("wamid.1", "hola")))
    assert full.status_code == 503 and full["Retry-After"] == "30"
    assert Alert.objects.filter(kind="ingest.shedding", source="channels").exists()
    settings.CHANNELS_PLATFORM = {**settings.CHANNELS_PLATFORM, "INBOUND_MAX_PENDING": 1000}
    cache.delete(ingest.PENDING_KEY)
    ingest.check_capacity()
    assert Alert.objects.get(kind="ingest.shedding", source="channels").status == "resolved"


# ------------------------------------------------------------------ BR-IN-04/06/07/08
def test_first_message_opens_conversation_with_greeting_and_reply(wa, send):
    resp = send(wa_doc(text("wamid.1", "hola")))
    assert resp.status_code == 200 and resp.json() == {"accepted": 1}
    conv = Conversation.objects.get()
    assert conv.channel_id == wa.id and conv.external_thread_id == "573001"
    assert conv.customer.name == "Laura" and conv.customer.phone == "573001"
    assert conv.customer.external_id == f"whatsapp:{wa.id}:573001"
    bodies = list(conv.messages.values_list("sender_type", "body"))
    assert bodies[0] == ("customer", "hola")
    assert bodies[1][0] == "bot" and bodies[1][1].startswith("¡Hola Laura!")
    item = ChannelInbound.objects.get()
    assert item.status == "done" and item.conversation_id == conv.id


def test_redelivery_is_idempotent_and_menu_option_by_value(wa, send):
    send(wa_doc(text("wamid.1", "hola")))
    send(wa_doc(text("wamid.1", "hola")))  # Meta reenvía el mismo evento
    conv = Conversation.objects.get()
    assert conv.messages.filter(sender_type="customer").count() == 1
    assert ChannelInbound.objects.count() == 1
    option = conv.messages.filter(sender_type="bot", payload__has_key="options").last().payload["options"][0]
    interactive = {
        "from": "573001",
        "id": "wamid.2",
        "type": "interactive",
        "interactive": {"type": "list_reply", "list_reply": {"id": option["value"], "title": option["label"]}},
    }
    send(wa_doc(interactive))
    conv.refresh_from_db()
    assert conv.bot_state == "topic_menu"
    assert conv.messages.filter(sender_type="customer").last().payload == {"value": option["value"]}


def test_non_text_message_gets_text_only_notice(wa, send):
    send(wa_doc(text("wamid.1", "hola")))
    image = {"from": "573001", "id": "wamid.2", "type": "image", "image": {"id": "M1", "mime_type": "image/png"}}
    send(wa_doc(image))
    conv = Conversation.objects.get()
    customer_msg = conv.messages.filter(sender_type="customer").last()
    assert customer_msg.body == "📷 Imagen recibida" and customer_msg.payload["media"]["id"] == "M1"
    last_bot = conv.messages.filter(sender_type="bot").last()
    assert last_bot.body.startswith("Por ahora solo puedo leer texto") and last_bot.payload["options"]
    assert conv.bot_state == "main_menu"


def test_thread_reuse_csat_and_new_conversation_after_close(wa, send, agent):
    from apps.conversations import services

    send(wa_doc(text("wamid.1", "hola")))
    conv = Conversation.objects.get()
    send(wa_doc(text("wamid.2", "asesor")))
    services.accept(conv.id, agent)
    services.resolve(conv.id, agent)
    conv.refresh_from_db()
    assert conv.bot_state == "csat"
    send(wa_doc(text("wamid.3", "5")))  # respuesta a la encuesta: misma conversación
    conv.refresh_from_db()
    assert conv.csat == 5 and conv.status == "closed"
    send(wa_doc(text("wamid.4", "hola otra vez")))
    assert Conversation.objects.count() == 2
    new = Conversation.objects.order_by("-id").first()
    assert new.customer_id == conv.customer_id  # mismo cliente por canal y número
    assert Customer.objects.count() == 1


def test_messenger_message_and_name(fb, send):
    doc = {
        "object": "page",
        "entry": [
            {"id": "PG1", "messaging": [{"sender": {"id": "PSID12345"}, "message": {"mid": "m1", "text": "hola"}}]}
        ],
    }
    resp = send(doc, kind="messenger", secret="fb-secret")
    assert resp.json() == {"accepted": 1}
    conv = Conversation.objects.get()
    assert conv.customer.name == "Cliente Messenger ····2345" and conv.customer.phone == ""


def test_empty_text_and_long_text_are_normalized(wa, send):
    send(wa_doc(text("wamid.1", "   ")))
    send(wa_doc(text("wamid.2", "x" * 5000)))
    bodies = list(Message.objects.filter(sender_type="customer").values_list("body", flat=True))
    assert bodies[0] == "(mensaje vacío)" and len(bodies[1]) == 4000 and bodies[1].endswith("…")


def test_batch_is_accepted_with_bounded_queries(wa):
    doc = wa_doc(*[text(f"wamid.{i}", "hola") for i in range(20)])
    with CaptureQueriesContext(connection) as ctx:
        resp = post(doc)
    assert resp.json() == {"accepted": 20}
    assert len(ctx.captured_queries) <= 12  # constante: no crece con el tamaño del lote


# ------------------------------------------------------------------ bandeja: reintentos y operación
def test_process_skips_final_and_thread_lock_retries(wa):
    item = ChannelInbound.objects.create(
        channel=wa, external_id="wamid.9", kind="message", thread_id="573001", payload={"text": "hola"}
    )
    cache.add(f"chthread:{wa.id}:573001", 1, 30)
    tasks.process_channel_inbound.apply(args=[item.id])  # agota reintentos con el hilo ocupado
    item.refresh_from_db()
    assert item.status == "failed" and item.error_code == "retries_exhausted"
    assert inbound.process(item.id) == "skipped"


def test_unexpected_error_closes_failed(wa, monkeypatch):
    item = ChannelInbound.objects.create(
        channel=wa, external_id="wamid.9", kind="message", thread_id="573001", payload={"text": "hola"}
    )
    monkeypatch.setattr(inbound, "handle_message", lambda item: 1 / 0)
    assert inbound.process(item.id) == "failed"
    item.refresh_from_db()
    assert item.error_code == "ZeroDivisionError"


def test_service_error_closes_failed(wa, monkeypatch):
    from apps.conversations import services

    item = ChannelInbound.objects.create(
        channel=wa, external_id="wamid.9", kind="message", thread_id="573001", payload={"text": "hola"}
    )

    def boom(item):
        raise services.ServiceError("too_long", "x")

    monkeypatch.setattr(inbound, "handle_message", boom)
    assert inbound.process(item.id) == "failed"
    assert ChannelInbound.objects.get().error_code == "too_long"


def test_requeue_stale_and_purge(wa):
    old = timezone.now() - timedelta(minutes=10)
    a = ChannelInbound.objects.create(channel=wa, external_id="a", kind="message", thread_id="1", payload={"text": "x"})
    b = ChannelInbound.objects.create(channel=wa, external_id="b", kind="message", thread_id="2", payload={"text": "y"})
    ChannelInbound.objects.filter(pk=a.pk).update(received_at=old)
    ChannelInbound.objects.filter(pk=b.pk).update(status="processing", started_at=old, received_at=old)
    assert set(inbound.stale()) == {a.id, b.id}
    assert tasks.requeue_stale_channel_inbound() == 2
    assert ChannelInbound.objects.filter(status="done").count() == 2  # ambos se procesaron (eager)
    ChannelInbound.objects.update(received_at=timezone.now() - timedelta(days=40), status="done")
    assert tasks.purge_channel_data() == 2
    assert ChannelInbound.objects.filter(payload={}).count() == 2
    assert inbound.purge() == 0


def test_inbound_helpers():
    ch = Channel(kind="whatsapp", id=3)
    assert inbound.client_msg_id(ch, "wamid.1").startswith("wa:") and len(inbound.client_msg_id(ch, "x")) <= 64
    assert inbound.default_name(ch, "573001", "") == "Cliente WhatsApp"
    assert inbound.customer_key(ch, "9" * 100).__len__() == 64


def test_ingest_edge_cases(wa, settings, rf):
    settings.CHANNELS_PLATFORM = {**settings.CHANNELS_PLATFORM, "INBOUND_MAX_BYTES": 10}
    declared = rf.post("/x", data=b"{}", content_type="application/json", CONTENT_LENGTH="99")
    with pytest.raises(Exception) as declared_info:
        ingest.read_body(declared)
    assert declared_info.value.status_code == 413
    from types import SimpleNamespace

    lying = SimpleNamespace(META={"CONTENT_LENGTH": "abc"}, body=b"0123456789ABC")  # sin longitud fiable
    with pytest.raises(Exception) as info:
        ingest.read_body(lying)
    assert info.value.status_code == 413
    with pytest.raises(Exception):
        ingest.parse_json(b"\xff\xfe")
    assert ingest.accept("whatsapp", {"object": "otro"}, {"PN1": wa}) == []
    ingest.schedule([])  # sin eventos: no encola nada
    settings.CHANNELS_PLATFORM = {**settings.CHANNELS_PLATFORM, "INBOUND_MAX_PENDING": 1000}
    cache.delete(ingest.PENDING_KEY)
    ingest.check_capacity()  # holgado y sin racha de saturación: no hace nada
