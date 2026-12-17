"""U1 — alertas (BR-AL-01..06, FR-06): dedupe, silencio de Slack, auto-resolución, WS, API, hooks."""

from datetime import timedelta

import httpx
import pytest
from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from django.contrib.auth import get_user_model
from django.utils import timezone
from hypothesis import HealthCheck, given
from hypothesis import settings as hsettings
from hypothesis import strategies as st
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.models import Agent
from apps.alerts import hooks, notify, services, tasks
from apps.alerts.models import Alert
from apps.conversations import dispatch
from apps.integrations.resilience import CircuitBreaker, TransientError
from config.asgi import application

pytestmark = pytest.mark.django_db


def make(kind="contract.error", severity="warning", source="wuala", **kw):
    return services.raise_alert(kind, severity=severity, source=source, message=f"{kind} en {source}", **kw)


@pytest.fixture
def slack(settings, monkeypatch):
    settings.INTEGRATION_PLATFORM = {
        **settings.INTEGRATION_PLATFORM,
        "SLACK_ALERT_WEBHOOK_URL": "https://hooks.slack.test/x",
    }
    sent = []
    monkeypatch.setattr(notify, "enqueue_slack", sent.append)
    return sent


# ------------------------------------------------------------------ deduplicación
@hsettings(max_examples=15, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(n=st.integers(min_value=1, max_value=12))
def test_n_repetitions_make_one_alert_with_count_n(n):
    Alert.objects.all().delete()
    for _ in range(n):
        make()
    assert Alert.objects.count() == 1
    assert Alert.objects.get().count == n


def test_distinct_sources_are_distinct_alerts():
    make(source="a")
    make(source="b")
    assert Alert.objects.count() == 2


def test_resolved_alert_is_not_reopened_a_new_one_is_created():
    first = make()
    services.resolve(first.id)
    second = make()
    assert second.id != first.id and second.count == 1


def test_escalated_severity_reopens_acked_alert(agent):
    alert = make(severity="warning")
    services.ack(alert.id, by=agent)
    again = make(severity="critical")
    assert again.id == alert.id and again.status == "open" and again.severity == "critical"
    make(severity="info")  # una repetición de menor severidad no baja la severidad
    alert.refresh_from_db()
    assert alert.severity == "critical" and alert.count == 3


def test_data_is_bounded_to_4kb():
    small = make(kind="a", data={"x": 1})
    assert small.data == {"x": 1}
    big = make(kind="b", data={"blob": "x" * 10_000, "k": 1})
    assert big.data == {"truncated": True, "keys": ["blob", "k"]}


def test_fields_are_truncated():
    alert = services.raise_alert("k" * 60, severity="info", source="s" * 100, message="m" * 400)
    assert len(alert.kind) == 40 and len(alert.source) == 80 and len(alert.message) == 300


def test_race_on_create_is_treated_as_repetition(monkeypatch):
    """Si otro proceso crea la alerta entre la búsqueda y el insert, se cuenta como repetición."""
    existing = make()
    real_filter = Alert.objects.select_for_update

    calls = {"n": 0}

    class FirstLookupMisses:
        def __init__(self, qs):
            self.qs = qs

        def filter(self, *a, **k):
            calls["n"] += 1
            if calls["n"] == 1:
                return Alert.objects.none()
            return self.qs.filter(*a, **k)

        def get(self, *a, **k):
            return self.qs.get(*a, **k)

    monkeypatch.setattr(Alert.objects, "select_for_update", lambda: FirstLookupMisses(real_filter()))
    again = make()
    assert again.id == existing.id and again.count == 2


# ------------------------------------------------------------------ Slack y silencio
def test_slack_off_without_url(monkeypatch):
    sent = []
    monkeypatch.setattr(notify, "enqueue_slack", sent.append)
    make(severity="critical")
    assert sent == []


def test_slack_once_per_silence_window(slack, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        alert = make(severity="warning")
        make(severity="warning")
    assert slack == [alert.id]
    Alert.objects.filter(pk=alert.pk).update(notified_at=timezone.now() - timedelta(seconds=301))
    with django_capture_on_commit_callbacks(execute=True):
        make(severity="warning")
    assert slack == [alert.id, alert.id]


def test_slack_skips_info_and_broker_down(slack, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        make(kind="x", severity="info")
        make(kind="broker.down", severity="critical", source="broker")
    assert slack == []


def test_post_to_slack_uses_timeout_and_payload(slack):
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200)

    alert = make(severity="critical")
    notify.post_to_slack(alert, client=httpx.Client(transport=httpx.MockTransport(handler)))
    assert seen[0].url == "https://hooks.slack.test/x"
    assert b"CRITICAL" in seen[0].content and b"contract.error" in seen[0].content


@pytest.mark.parametrize(("status", "raises"), [(503, True), (429, True), (400, False)])
def test_post_to_slack_status_handling(slack, status, raises):
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(status)))
    alert = make()
    if raises:
        with pytest.raises(TransientError):
            notify.post_to_slack(alert, client=client)
    else:
        notify.post_to_slack(alert, client=client)  # 4xx: se registra, no se reintenta


def test_post_to_slack_network_error_opens_breaker(slack):
    def boom(request):
        raise httpx.ConnectError("caído")

    client = httpx.Client(transport=httpx.MockTransport(boom))
    with pytest.raises(TransientError):
        notify.post_to_slack(make(), client=client)
    assert CircuitBreaker("slack", failures=5, cooldown=30)._load().failures == 1


def test_post_to_slack_noop_without_url():
    notify.post_to_slack(make())  # sin URL: no hace nada


def test_send_slack_task(monkeypatch, slack):
    alert = make()
    posted = []
    monkeypatch.setattr(notify, "post_to_slack", posted.append)
    tasks.send_slack.apply(args=[alert.id])
    assert posted == [alert]
    assert tasks.send_slack.apply(args=[999_999]).result == "missing"


def test_send_slack_task_retries_then_gives_up(monkeypatch, slack):
    alert = make()
    calls = []

    def fail(a):
        calls.append(1)
        raise TransientError("caído")

    monkeypatch.setattr(notify, "post_to_slack", fail)
    assert tasks.send_slack.apply(args=[alert.id]).result == "escalated"
    assert len(calls) == 4  # 1 + 3 reintentos


def test_enqueue_slack_routes_to_callbacks_queue(monkeypatch):
    seen = {}
    monkeypatch.setattr(dispatch, "safe_delay", lambda task, *a, **kw: seen.update(task=task, args=a, **kw))
    notify.enqueue_slack(7)
    assert seen["task"] is tasks.send_slack and seen["args"] == (7,) and seen["queue"] == "callbacks"


# ------------------------------------------------------------------ auto-resolución
def test_condition_alert_auto_resolves_only_when_auto_resolvable():
    cond = make(kind="circuit.open", source="wuala", auto_resolvable=True)
    manual = make(kind="contract.error", source="wuala")
    assert services.resolve_condition("circuit.open", "wuala") == 1
    assert services.resolve_condition("contract.error", "wuala") == 0
    cond.refresh_from_db()
    manual.refresh_from_db()
    assert cond.status == "resolved" and cond.resolved_by is None and manual.status == "open"


def test_ack_and_resolve_are_idempotent(agent):
    alert = make()
    services.ack(alert.id, by=agent)
    services.ack(alert.id, by=agent)
    resolved = services.resolve(alert.id, by=agent)
    assert resolved.status == "resolved" and resolved.acked_by == agent and resolved.resolved_by == agent
    assert services.resolve(alert.id).resolved_by == agent  # no cambia
    with pytest.raises(services.AlertNotFound):
        services.ack(999_999, by=agent)


def test_purge_resolved_in_batches():
    for i in range(5):
        a = make(kind=f"k{i}")
        services.resolve(a.id)
    Alert.objects.update(resolved_at=timezone.now() - timedelta(days=91))
    make(kind="abierta")
    assert services.purge_resolved(days=90, batch=2) == 5
    assert list(Alert.objects.values_list("kind", flat=True)) == ["abierta"]


# ------------------------------------------------------------------ hooks de infraestructura
def test_breaker_open_and_close_raise_and_resolve_alert():
    cb = CircuitBreaker("wuala-hook", failures=1, cooldown=0)
    cb.on_failure()
    alert = Alert.objects.get(kind="circuit.open")
    assert alert.source == "wuala-hook" and alert.severity == "critical" and alert.auto_resolvable
    cb.before_call()  # cooldown 0 → half_open
    cb.on_success()
    alert.refresh_from_db()
    assert alert.status == "resolved"


def test_broker_down_and_up_hooks(monkeypatch):
    monkeypatch.setattr(dispatch, "_broker_down", False)

    class Down:
        name = "t.down"

        def apply_async(self, **kw):
            raise ConnectionError("x")

    class Up:
        name = "t.up"

        def apply_async(self, **kw):
            return "ok"

    dispatch.safe_delay(Down())
    alert = Alert.objects.get(kind="broker.down")
    assert alert.data == {"task": "t.down", "error": "ConnectionError"}
    dispatch.safe_delay(Up())
    alert.refresh_from_db()
    assert alert.status == "resolved"


def test_hooks_reentrancy_guard_and_error_swallowing(monkeypatch):
    calls = []

    def reenter(provider):
        calls.append(provider)
        hooks.breaker_opened("anidado")  # reentrada: se ignora

    monkeypatch.setattr(services, "raise_alert", lambda *a, **k: reenter(k["source"]))
    hooks.breaker_opened("externo")
    assert calls == ["externo"]
    monkeypatch.setattr(services, "raise_alert", lambda *a, **k: 1 / 0)
    assert hooks.breaker_opened("x") is None  # el error no se propaga


def test_stuck_sweep_raises_and_resolves(monkeypatch):
    from apps.conversations import tasks as conv_tasks

    conv_tasks._report_stuck(3)
    alert = Alert.objects.get(kind="conversations.stuck")
    assert alert.data == {"escalated": 3}
    conv_tasks._report_stuck(0)
    alert.refresh_from_db()
    assert alert.status == "resolved"


# ------------------------------------------------------------------ API v1
@pytest.fixture
def api(agent):
    client = APIClient()
    client.force_authenticate(agent.user)
    return client


def test_api_requires_agent():
    user = get_user_model().objects.create_user("nadie", password="x")
    client = APIClient()
    assert client.get("/api/v1/alerts/").status_code == 401
    assert client.get("/api/v1/alerts/").json()["error"]["code"] == "not_authenticated"
    client.force_authenticate(user)  # usuario sin perfil de agente
    resp = client.get("/api/v1/alerts/")
    assert resp.status_code == 403 and resp.json()["error"]["code"] == "forbidden"


def test_api_list_filters_and_cursor(api, django_assert_max_num_queries):
    for i in range(5):
        make(kind=f"k{i}", severity="critical" if i % 2 else "warning")
    with django_assert_max_num_queries(3):
        page = api.get("/api/v1/alerts/?limit=2").json()
    assert len(page["results"]) == 2 and page["next"]
    rest = api.get(page["next"]).json()
    assert len(rest["results"]) == 2
    crit = api.get("/api/v1/alerts/?severity=critical").json()["results"]
    assert {a["severity"] for a in crit} == {"critical"} and len(crit) == 2
    assert api.get("/api/v1/alerts/?status=open").json()["results"]


@pytest.mark.parametrize("query", ["status=raro", "severity=raro"])
def test_api_rejects_invalid_filters(api, query):
    resp = api.get(f"/api/v1/alerts/?{query}")
    assert resp.status_code == 422 and resp.json()["error"]["code"] == "invalid_input"


def test_api_ack_and_resolve(api, agent):
    alert = make()
    data = api.post(f"/api/v1/alerts/{alert.id}/ack").json()
    assert data["status"] == "acked" and data["acked_by"] == agent.display_name
    assert api.post(f"/api/v1/alerts/{alert.id}/resolve").json()["status"] == "resolved"
    missing = api.post("/api/v1/alerts/999999/ack")
    assert missing.status_code == 404 and missing.json() == {
        "error": {"code": "not_found", "message": "La alerta no existe."}
    }


def test_schema_documents_v1_only(api):
    resp = APIClient().get("/api/schema/")
    assert resp.status_code == 200
    body = resp.content.decode()
    assert "/api/v1/alerts/" in body and "/api/conversations" not in body


# ------------------------------------------------------------------ WS
@pytest.mark.django_db(transaction=True)
async def test_alert_event_reaches_agent_websocket():
    user = await database_sync_to_async(get_user_model().objects.create_user)("ws", password="x")
    agent = await database_sync_to_async(Agent.objects.create)(user=user, level=3)
    token = await database_sync_to_async(lambda: str(AccessToken.for_user(agent.user)))()
    desk = WebsocketCommunicator(application, f"/ws/agent/?token={token}", headers=[(b"origin", b"http://localhost")])
    ok, _ = await desk.connect()
    assert ok
    await database_sync_to_async(make)(kind="external.test", severity="critical")
    for _ in range(30):
        msg = await desk.receive_json_from(timeout=3)
        if msg["type"] == "alert":
            assert msg["data"]["kind"] == "external.test" and msg["data"]["count"] == 1
            break
    else:
        raise AssertionError("no llegó el evento alert")
    await desk.disconnect()
