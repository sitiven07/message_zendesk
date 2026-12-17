"""Validación de entradas (REST/WS/reglas), cabeceras de seguridad, readiness, login y perfil de producción."""

import os
import subprocess
import sys
from pathlib import Path

import pytest
from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from django.core.exceptions import ValidationError
from django.core.management import CommandError, call_command
from rest_framework.test import APIClient

from apps.accounts.ws_auth import make_widget_token
from apps.conversations import services
from apps.conversations.models import Conversation
from apps.knowledge.models import CorrectionRule, Topic
from config.asgi import application

from .conftest import say

pytestmark = pytest.mark.django_db(transaction=True)
BACKEND = Path(__file__).resolve().parent.parent


@pytest.fixture
def api(agent):
    client = APIClient()
    client.force_authenticate(agent.user)
    return client


# ------------------------------------------------------------------ REST
@pytest.mark.parametrize(
    "url",
    [
        "/api/conversations/?limit=abc",
        "/api/conversations/?limit=0",
        "/api/conversations/?limit=201",
        "/api/conversations/?status=foo",
        "/api/conversations/?status=bot,nope",
        "/api/conversations/1/messages/?before=x",
        "/api/conversations/1/messages/?before=0",
        "/api/conversations/1/messages/?limit=-1",
    ],
)
def test_invalid_query_params_return_400(api, url):
    resp = api.get(url)
    assert resp.status_code == 400, resp.content


def test_valid_query_params_ok(api):
    assert api.get("/api/conversations/?limit=200&status=bot,queued&q=99999999999999").status_code == 200
    assert api.get("/api/conversations/1/messages/?before=10&limit=5").status_code == 200


def test_unauthenticated_is_rejected():
    assert APIClient().get("/api/conversations/").status_code == 401


# ------------------------------------------------------------------ WebSocket
async def test_ws_rejects_invalid_payloads(seeded):
    conv = await database_sync_to_async(services.open_conversation)(name="WS")
    comm = WebsocketCommunicator(
        application, f"/ws/chat/?token={make_widget_token(conv.id)}", headers=[(b"origin", b"http://localhost")]
    )
    ok, _ = await comm.connect()
    assert ok

    async def next_of(*kinds):
        for _ in range(30):
            msg = await comm.receive_json_from(timeout=3)
            if msg["type"] in kinds:
                return msg
        raise AssertionError(kinds)

    await comm.send_to(text_data="{no es json")
    assert (await next_of("error"))["code"] == "invalid_json"
    await comm.send_to(text_data="[1, 2]")
    assert (await next_of("error"))["code"] == "invalid"
    await comm.send_to(text_data="x" * 70_000)
    assert (await next_of("error"))["code"] == "too_large"
    await comm.send_json_to({"type": "message.send", "body": "hola", "client_msg_id": "../../etc", "ref": 5})
    ack = await next_of("ack")
    assert ack["ok"] is False and ack["code"] == "invalid"
    await comm.send_json_to({"type": "message.send", "body": "hola", "value": "v" * 500, "ref": 6})
    ack = await next_of("ack")
    assert ack["ok"] is False and ack["code"] == "invalid"
    await comm.disconnect()


async def test_ws_bad_token_is_closed():
    comm = WebsocketCommunicator(application, "/ws/chat/?token=falso", headers=[(b"origin", b"http://localhost")])
    ok, code = await comm.connect()
    if ok:  # se acepta y se cierra con 4401
        assert (await comm.receive_output(timeout=3))["type"] == "websocket.close"
    await comm.disconnect()


# ------------------------------------------------------------------ CSAT
@pytest.mark.parametrize("value", ["csat:99", "csat:abc", "csat:", "csat:0"])
def test_invalid_csat_values_are_not_stored(seeded, value):
    conv = services.open_conversation(name="C")
    say(conv, "Técnica", "cat:tecnica")
    say(conv, "2")
    say(conv, "sí")
    assert conv.bot_state == "csat"
    say(conv, "x", value)  # no debe lanzar excepción
    assert conv.csat is None


# ------------------------------------------------------------------ esquema de reglas
def test_seeded_rules_and_topics_pass_validation(seeded):
    for rule in CorrectionRule.objects.all():
        rule.full_clean()
    for topic in Topic.objects.all():
        topic.full_clean()


@pytest.mark.parametrize(
    "conditions",
    [
        {"fact": "x"},
        [{"op": "eq", "value": 1}],
        [{"fact": "a", "op": "regex", "value": "."}],
        [{"fact": "a", "op": "eq"}],
        [{"fact": "a", "op": "in", "value": 3}],
        [{"fact": "a", "value": 1, "extra": True}],
        ["texto"],
    ],
)
def test_invalid_conditions_rejected(seeded, conditions):
    rule = CorrectionRule.objects.filter(action="api").first()
    rule.conditions = conditions
    with pytest.raises(ValidationError) as exc:
        rule.full_clean()
    assert "conditions" in exc.value.message_dict


def test_rule_requires_operation_for_api_and_category_for_redirect(seeded):
    rule = CorrectionRule.objects.first()
    rule.action, rule.operation_id = "api", ""
    with pytest.raises(ValidationError, match="operation_id"):
        rule.full_clean()
    rule.action, rule.redirect_category = "redirect", ""
    with pytest.raises(ValidationError, match="redirect_category"):
        rule.full_clean()


def test_invalid_topic_facts_rejected(seeded):
    topic = Topic.objects.first()
    topic.facts = [{"name": "order"}]
    with pytest.raises(ValidationError):
        topic.full_clean()


def test_rest_rule_update_validates_schema(seeded, agent):
    agent.is_supervisor = True
    agent.save()
    client = APIClient()
    client.force_authenticate(agent.user)
    rule = CorrectionRule.objects.first()
    resp = client.patch(f"/api/knowledge/rules/{rule.id}/", {"conditions": [{"fact": "a", "op": "zz"}]}, format="json")
    assert resp.status_code == 400 and "conditions" in resp.json()
    resp = client.patch(f"/api/knowledge/rules/{rule.id}/", {"priority": 7}, format="json")
    assert resp.status_code == 200


# ------------------------------------------------------------------ salud y cabeceras
def test_readiness_ok_and_security_headers(client):
    resp = client.get("/api/health/ready/")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ready" and set(body["checks"]) == {"db", "cache", "channels"}
    assert "default-src" in resp["Content-Security-Policy"]
    assert resp["X-Content-Type-Options"] == "nosniff"
    assert resp["Referrer-Policy"]
    assert resp["X-Request-ID"]


def test_request_id_is_propagated_if_valid_and_replaced_if_not(client):
    assert client.get("/health/", HTTP_X_REQUEST_ID="abc12345-xyz").headers["X-Request-ID"] == "abc12345-xyz"
    assert client.get("/health/", HTTP_X_REQUEST_ID="<script>").headers["X-Request-ID"] != "<script>"


def test_readiness_reports_failure(client, monkeypatch):
    monkeypatch.setattr("config.health.cache.get", lambda *a, **k: None)
    resp = client.get("/api/health/ready/")
    assert resp.status_code == 503 and resp.json()["checks"]["cache"] != "ok"


# ------------------------------------------------------------------ login
def test_login_is_throttled_by_ip(db):
    client = APIClient()
    codes = [
        client.post("/api/auth/token/", {"username": f"u{i}", "password": "mala"}, format="json").status_code
        for i in range(6)
    ]
    assert codes[:5] == [401] * 5 and codes[5] == 429


# ------------------------------------------------------------------ seed y producción
def test_demo_seed_blocked_in_production(db, settings):
    settings.DJANGO_ENV = "production"
    with pytest.raises(CommandError):
        call_command("seed_support", "--demo", verbosity=0)


# Clave Fernet de prueba (base64 de 32 bytes fijos); nunca se usa fuera de los tests.
TEST_FERNET_KEY = "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="


def test_production_settings_pass_deploy_check():
    env = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": "config.settings",
        "DJANGO_ENV": "production",
        "DJANGO_DEBUG": "0",
        "DJANGO_SECRET_KEY": "k" * 30 + "-prod-secret-" + "z" * 30,
        "DJANGO_ALLOWED_HOSTS": "soporte.example.com",
        "CORS_ALLOWED_ORIGINS": "https://soporte.example.com",
        "CSRF_TRUSTED_ORIGINS": "https://soporte.example.com",
        "DATABASE_URL": "sqlite:///:memory:",
        "FIELD_ENCRYPTION_KEY": TEST_FERNET_KEY,
    }
    proc = subprocess.run(  # noqa: S603 - comando fijo, sin entrada externa
        [sys.executable, "manage.py", "check", "--deploy", "--fail-level", "WARNING"],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_production_rejects_weak_secret():
    env = {**os.environ, "DJANGO_SETTINGS_MODULE": "config.settings", "DJANGO_ENV": "production"}
    env.pop("DJANGO_SECRET_KEY", None)
    proc = subprocess.run(  # noqa: S603
        [sys.executable, "-c", "import django; django.setup()"],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode != 0 and "SECRET_KEY" in proc.stderr


def test_conversation_model_untouched_by_validation(seeded):
    # sanidad: abrir conversación sigue funcionando con el perfil de pruebas
    assert services.open_conversation(name="Z").status == Conversation.Status.BOT


def test_production_requires_field_encryption_key():
    """NFR-S16: sin FIELD_ENCRYPTION_KEY fuera de local, la aplicación no arranca."""
    env = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": "config.settings",
        "DJANGO_ENV": "production",
        "DJANGO_SECRET_KEY": "k" * 30 + "-prod-secret-" + "z" * 30,
        "DJANGO_ALLOWED_HOSTS": "soporte.example.com",
        "DATABASE_URL": "sqlite:///:memory:",
    }
    env.pop("FIELD_ENCRYPTION_KEY", None)
    proc = subprocess.run(  # noqa: S603 - comando fijo, sin entrada externa
        [sys.executable, "manage.py", "check"], cwd=BACKEND, env=env, capture_output=True, text=True, timeout=120
    )
    assert proc.returncode != 0
    assert "FIELD_ENCRYPTION_KEY" in proc.stderr


def test_env_examples_have_no_inline_comment_on_empty_values():
    """Docker Compose toma `KEY=   # texto` como valor «# texto» (defecto hallado en BT-SMOKE de U1)."""
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    bad = []
    for name in (".env.example", ".env.local.example"):
        for n, line in enumerate((root / name).read_text(encoding="utf-8").splitlines(), 1):
            if re.match(r"^[A-Z0-9_]+=\s*#", line):
                bad.append(f"{name}:{n}: {line}")
    assert not bad, bad
