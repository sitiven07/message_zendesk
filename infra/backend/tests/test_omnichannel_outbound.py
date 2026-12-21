"""U2 — salida a canales: qué se envía, orden, ventana de 24 h, fallos, acuses y API de canales."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.models import Agent
from apps.alerts.models import Alert
from apps.conversations import services
from apps.conversations.models import Message
from apps.integrations.resilience import TransientError
from apps.omnichannel import outbound, tasks
from apps.omnichannel import services as channel_services
from apps.omnichannel.adapters import mock
from apps.omnichannel.models import Channel, ChannelInbound, OutboundDelivery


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
def run(django_capture_on_commit_callbacks):
    def _run(fn, *args, **kwargs):
        with django_capture_on_commit_callbacks(execute=True):
            return fn(*args, **kwargs)

    return _run


def open_thread(channel, thread="573001", run=None):
    conv = services.open_conversation(name="Laura", channel=channel, external_thread_id=thread, start_bot=False)
    run(services.post_customer_message, conv.id, body="hola", client_msg_id=f"wa:{thread}:1")
    conv.refresh_from_db()
    return conv


def deliveries(conv):
    return list(OutboundDelivery.objects.filter(conversation=conv).order_by("id").values_list("status", flat=True))


# ------------------------------------------------------------------ BR-OUT-01/02/03
def test_bot_reply_is_delivered_in_order_with_buttons_or_list(wa, run):
    mock.SENT.clear()
    conv = open_thread(wa, run=run)
    assert deliveries(conv) == ["sent", "sent"]  # saludo + menú
    menu = mock.SENT[-1]["body"]
    assert menu["to"] == "573001" and menu["type"] == "interactive" and menu["interactive"]["type"] == "list"
    assert all(d.external_id for d in OutboundDelivery.objects.all())


def test_web_conversations_and_internal_notes_are_not_sent(wa, run, agent):
    web = Channel.objects.create(kind="web", name="Widget X")
    conv = services.open_conversation(name="Ana", channel=web, start_bot=False)
    run(services.post_customer_message, conv.id, body="hola")
    legacy = run(services.open_conversation, name="Sin canal")
    run(services.post_bot_message, legacy, "hola")
    assert not OutboundDelivery.objects.exists()
    wa_conv = open_thread(wa, run=run)
    before = OutboundDelivery.objects.count()
    run(services.post_agent_message, wa_conv.id, agent, body="nota", internal=True)
    run(services.post_internal_note, wa_conv, "nota 2")
    assert OutboundDelivery.objects.count() == before


def test_agent_message_has_author_prefix(wa, run, agent):
    mock.SENT.clear()
    conv = open_thread(wa, run=run)
    run(services.post_agent_message, conv.id, agent, body="Te ayudo")
    assert mock.SENT[-1]["body"]["text"]["body"] == "*Ana*: Te ayudo"


def test_inactive_channel_does_not_send(wa, run):
    conv = open_thread(wa, run=run)
    count = OutboundDelivery.objects.count()
    wa.is_active = False
    wa.save()
    run(services.post_bot_message, conv, "hola")
    assert OutboundDelivery.objects.count() == count


# ------------------------------------------------------------------ BR-OUT-07 ventana
def test_window_closed_blocks_and_notes(wa, run, agent):
    conv = open_thread(wa, run=run)
    Message.objects.filter(conversation=conv, sender_type="customer").update(
        created_at=timezone.now() - timedelta(hours=25)
    )
    run(services.post_agent_message, conv.id, agent, body="¿Sigues ahí?")
    assert deliveries(conv)[-1] == "blocked_window"
    note = conv.messages.filter(visibility="internal").last()
    assert note.body.startswith("Ventana de 24 h cerrada")
    assert outbound.window_closed(conv.id) is True
    empty = services.open_conversation(name="X", channel=wa, external_thread_id="1", start_bot=False)
    assert outbound.window_closed(empty.id) is True


def test_meta_window_error_maps_to_blocked(wa, run):
    conv = open_thread(wa, thread="OLD1", run=run)
    assert set(deliveries(conv)) == {"blocked_window"}


# ------------------------------------------------------------------ BR-OUT-08 fallos
def test_transient_failure_exhausts_retries_alerts_and_continues(wa, run):
    conv = open_thread(wa, thread="ERR1", run=run)
    assert deliveries(conv) == ["failed", "failed"]
    assert conv.messages.filter(visibility="internal", body__startswith="No se pudo entregar").count() == 2
    alert = Alert.objects.get(kind="channel.delivery_failed")
    assert alert.severity == "warning" and alert.source == f"channel:{wa.id}"
    assert OutboundDelivery.objects.first().error_code == "send_exhausted"


def test_permanent_failure_raises_critical_alert_and_resolves_on_success(wa, run, monkeypatch):
    conv = open_thread(wa, thread="AUTH1", run=run)
    assert set(deliveries(conv)) == {"failed"}
    alert = Alert.objects.get(kind="channel.misconfigured")
    assert alert.severity == "critical" and alert.status == "open"
    open_thread(wa, thread="573999", run=run)
    alert.refresh_from_db()
    assert alert.status == "resolved"


def test_invalid_recipient_fails_without_channel_alert(wa, run):
    conv = open_thread(wa, thread="BAD1", run=run)
    assert set(deliveries(conv)) == {"failed"}
    assert not Alert.objects.filter(kind__startswith="channel.").exists()


def test_missing_token_is_misconfigured(wa, run, monkeypatch):
    monkeypatch.delenv("WA_TOKEN_T")
    conv = open_thread(wa, run=run)
    assert set(deliveries(conv)) == {"failed"}
    assert OutboundDelivery.objects.first().error_code == "missing_credentials"
    assert Alert.objects.filter(kind="channel.misconfigured").exists()


def test_lock_held_means_retry_and_idempotent_task(wa, run):
    conv = open_thread(wa, run=run)
    msg = services.post_bot_message(conv, "pendiente")
    OutboundDelivery.objects.create(message=msg, conversation=conv, channel=wa)
    cache.add(f"chsend:{conv.id}", 1, 30)
    with pytest.raises(TransientError):
        outbound.deliver(conv.id)
    cache.delete(f"chsend:{conv.id}")
    assert tasks.deliver_message.apply(args=[conv.id]).get() == "processed:1"
    assert tasks.deliver_message.apply(args=[conv.id]).get() == "processed:0"
    outbound.exhausted(conv.id)  # sin pendientes: no hace nada


# ------------------------------------------------------------------ BR-OUT-09 acuses
def ack(channel, external_id, status, **payload):
    item = ChannelInbound(channel=channel, external_id=external_id, kind="status", thread_id="573001")
    item.payload = {"status": status, **payload}
    return outbound.apply_status(item)


def test_status_acks_only_move_forward(wa, run):
    conv = open_thread(wa, run=run)
    d = OutboundDelivery.objects.filter(conversation=conv).last()
    assert ack(wa, d.external_id, "delivered") == 1
    assert ack(wa, d.external_id, "read") == 1
    assert ack(wa, d.external_id, "delivered") == 0
    assert ack(wa, d.external_id, "failed") == 0
    d.refresh_from_db()
    assert d.status == "read"
    assert ack(wa, "desconocido", "read") == 0


def test_failed_ack_after_sent_marks_failed_with_note(wa, run):
    conv = open_thread(wa, run=run)
    d = OutboundDelivery.objects.filter(conversation=conv).last()
    assert ack(wa, d.external_id, "failed", error="Re-engagement") == 1
    d.refresh_from_db()
    assert d.status == "failed" and d.error == "Re-engagement"


def test_status_through_webhook_task(wa, run):
    conv = open_thread(wa, run=run)
    d = OutboundDelivery.objects.filter(conversation=conv).last()
    item = ChannelInbound.objects.create(
        channel=wa, external_id=d.external_id, kind="status", thread_id="573001", payload={"status": "read"}
    )
    assert tasks.process_channel_inbound.apply(args=[item.id]).get() == "done"
    d.refresh_from_db()
    assert d.status == "read"


def test_messenger_read_watermark(seeded, monkeypatch, run):
    monkeypatch.setenv("FB_TOKEN_T", "tok")
    page = Channel.objects.create(kind="messenger", name="FB", external_id="PG1", token_env="FB_TOKEN_T")
    conv = open_thread(page, thread="PSID1", run=run)
    watermark = int((timezone.now() + timedelta(seconds=5)).timestamp() * 1000)
    item = ChannelInbound(channel=page, external_id=f"read:PSID1:{watermark}", kind="status", thread_id="PSID1")
    item.payload = {"status": "read", "text": str(watermark)}
    assert outbound.apply_status(item) == 2
    assert set(deliveries(conv)) == {"read"}
    item.payload = {"status": "read", "text": "no-numero"}
    assert outbound.apply_status(item) == 0


# ------------------------------------------------------------------ API v1 de canales
def jwt(user):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(user)}")
    return client


@pytest.fixture
def sup(db):
    user = get_user_model().objects.create_user("sup", password="x")
    Agent.objects.create(user=user, level=3, is_supervisor=True)
    return jwt(user)


def test_channels_api_never_exposes_secrets(sup, agent, monkeypatch):
    monkeypatch.setenv("WA_TOKEN_T", "super-secreto")
    body = {
        "kind": "whatsapp",
        "name": "WA Soporte",
        "external_id": "PN9",
        "token_env": "WA_TOKEN_T",
        "app_secret_env": "WA_SECRET_T",
        "verify_token_env": "WA_VERIFY_T",
        "config": {"display_phone": "+57 300"},
    }
    resp = sup.post("/api/v1/channels/", body, format="json")
    assert resp.status_code == 201, resp.content
    data = resp.json()
    assert data["env_present"] == {
        "token_env_present": True,
        "app_secret_env_present": False,
        "verify_token_env_present": False,
    }
    assert "super-secreto" not in resp.content.decode()
    listing = sup.get("/api/v1/channels/").json()
    assert listing["results"][0]["name"] == "WA Soporte"
    pk = data["id"]
    assert sup.patch(f"/api/v1/channels/{pk}/", {"kind": "messenger"}, format="json").status_code == 422
    assert sup.patch(f"/api/v1/channels/{pk}/", {"token_env": "minusculas"}, format="json").status_code == 422
    assert sup.patch(f"/api/v1/channels/{pk}/", {"config": {"api_token": "x"}}, format="json").status_code == 422
    assert sup.patch(f"/api/v1/channels/{pk}/", {"is_active": False}, format="json").json()["is_active"] is False
    assert jwt(agent.user).get("/api/v1/channels/").status_code == 403


def test_channels_api_validation(sup):
    web = sup.post("/api/v1/channels/", {"kind": "web", "name": "W"}, format="json")
    assert web.status_code == 422
    missing = sup.post("/api/v1/channels/", {"kind": "whatsapp", "name": "WA"}, format="json")
    assert missing.status_code == 422
    errors = missing.json()["error"]["details"]
    assert {"token_env", "external_id"} <= set(errors)
    assert (
        sup.post("/api/v1/channels/", {"kind": "whatsapp", "name": "WA", "config": []}, format="json").status_code
        == 422
    )


def test_deliveries_endpoint(wa, run, agent):
    conv = open_thread(wa, run=run)
    resp = jwt(agent.user).get(f"/api/v1/conversations/{conv.id}/deliveries")
    assert resp.status_code == 200 and [d["status"] for d in resp.json()["results"]] == ["sent", "sent"]
    assert jwt(agent.user).get("/api/v1/conversations/999999/deliveries").status_code == 404
    assert channel_services.deliveries_for(conv.id)[0]["message_id"]


def test_channel_model_helpers(db, monkeypatch):
    ch = Channel(kind="web", name="W")
    ch.clean()
    assert ch.secret("token_env") == "" and not ch.is_external
    assert ch.as_ref()["kind"] == "web" and str(ch) == "W (web)"
    assert "pending" in str(OutboundDelivery(status="pending", message_id=1))


def test_channel_services_noop_paths(db):
    ch = channel_services.create_web_channel("W")
    channel_services.rename_web_channel(ch, "W")
    channel_services.set_active(ch, True)
    assert ch.name == "W" and ch.is_active
