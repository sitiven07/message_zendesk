"""U1 — webhook de entrada (BR-WH-01..12, BR-PR, BR-CO-01, BR-NT-01, BR-RT-01)."""

import json
import time
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from apps.alerts.models import Alert
from apps.conversations import dispatch
from apps.conversations.models import Conversation, ConversationEvent, Message
from apps.integrations import handlers, inbox, ingest, signing, tasks, tokens
from apps.integrations.models import InboundRequest, Integration
from apps.integrations.resilience import TransientError

pytestmark = pytest.mark.django_db

URL = "/api/v1/hooks/inbound/"
OPEN = {
    "type": "conversation.open",
    "data": {
        "customer": {"name": "Lucía", "email": "lucia@example.com"},
        "message": "Mi pedido no llega",
        "priority": 2,
    },
}


@pytest.fixture
def integ():
    return Integration.objects.create(name="slack-ops", kind="slack", signing_secret="s3cr3t")


@pytest.fixture
def token(integ):
    return tokens.issue_token(integ, scopes=["hooks:write", "requests:read"]).token


@pytest.fixture
def api(token):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return client


@pytest.fixture
def run_tasks(django_capture_on_commit_callbacks):
    """Ejecuta los on_commit (encolado eager) dentro de cada pedido."""

    def post(client, doc, key="k-1", **headers):
        body = doc if isinstance(doc, bytes) else json.dumps(doc).encode()
        with django_capture_on_commit_callbacks(execute=True):
            return client.post(URL, body, content_type="application/json", HTTP_IDEMPOTENCY_KEY=key, **headers)

    return post


def _post(client, doc, key="k-1", **headers):
    body = doc if isinstance(doc, bytes) else json.dumps(doc).encode()
    return client.post(URL, body, content_type="application/json", HTTP_IDEMPOTENCY_KEY=key, **headers)


def _platform(settings, **kw):
    settings.INTEGRATION_PLATFORM = {**settings.INTEGRATION_PLATFORM, **kw}


def code(resp):
    return resp.json()["error"]["code"]


# ------------------------------------------------------------------ orden de errores
def test_401_without_or_with_invalid_token_and_www_authenticate():
    resp = APIClient().post(URL, {}, format="json")
    assert resp.status_code == 401 and code(resp) == "not_authenticated"
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION="Bearer wst_aaaaaaaa_nope")
    resp = client.post(URL, {}, format="json")
    assert resp.status_code == 401 and code(resp) == "invalid_token"
    assert resp["WWW-Authenticate"].startswith("Bearer")


def test_jwt_users_cannot_use_the_webhook(agent):
    from rest_framework_simplejwt.tokens import AccessToken

    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(agent.user)}")
    assert client.post(URL, {}, format="json").status_code == 401


def test_403_without_hooks_write(integ):
    raw = tokens.issue_token(integ, scopes=["requests:read"]).token
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {raw}")
    resp = _post(client, OPEN)
    assert resp.status_code == 403 and code(resp) == "insufficient_scope"


def test_429_rate_limit_per_token_with_retry_after(api, settings):
    _platform(settings, INGEST_RATE="2/m")
    assert _post(api, OPEN, key="a").status_code == 202
    assert _post(api, OPEN, key="b").status_code == 202
    resp = _post(api, OPEN, key="c")
    assert resp.status_code == 429 and code(resp) == "rate_limited"
    assert 1 <= int(resp["Retry-After"]) <= 60


def test_503_overloaded_raises_alert_once_and_resolves_with_hysteresis(api, integ, settings):
    _platform(settings, INGEST_MAX_PENDING=1)
    for i in range(2):
        InboundRequest.objects.create(integration=integ, idempotency_key=f"p{i}", type="note.create")
    for _ in range(2):
        resp = _post(api, OPEN, key="x")
        assert resp.status_code == 503 and code(resp) == "overloaded" and resp["Retry-After"] == "30"
    alert = Alert.objects.get(kind="ingest.shedding")
    assert alert.count == 1 and alert.status == "open"
    InboundRequest.objects.all().delete()
    ingest.cache.delete(ingest.PENDING_KEY)
    assert _post(api, OPEN, key="x").status_code == 202
    alert.refresh_from_db()
    assert alert.status == "resolved"


def test_pending_approval_does_not_count_for_saturation(integ, settings):
    _platform(settings, INGEST_MAX_PENDING=0)
    InboundRequest.objects.create(integration=integ, idempotency_key="a", type="x", awaiting_approval=True)
    assert ingest.pending_count() == 0
    ingest.check_capacity()  # no lanza


def test_413_by_content_length_and_by_body(api, settings):
    _platform(settings, INGEST_MAX_BYTES=50)
    resp = _post(api, OPEN)
    assert resp.status_code == 413 and code(resp) == "payload_too_large"

    class Req:
        META = {"CONTENT_LENGTH": "x"}
        body = b"x" * 51

    with pytest.raises(ingest.ApiError) as exc:
        ingest.read_body(Req())
    assert exc.value.code == "payload_too_large"


def _signed(body: bytes, secret="s3cr3t", ts=None):
    ts = int(time.time()) if ts is None else ts
    return {"HTTP_X_WS_TIMESTAMP": str(ts), "HTTP_X_WS_SIGNATURE": signing.sign(secret, ts, body)}


def test_signature_required_missing_stale_bad_and_replayed(api, integ):
    integ.require_signature = True
    integ.save()
    body = json.dumps(OPEN).encode()
    assert code(_post(api, body)) == "bad_signature"
    assert code(_post(api, body, **_signed(body, ts=int(time.time()) - 301))) == "stale_timestamp"
    assert code(_post(api, body, **_signed(body, secret="otra"))) == "bad_signature"
    headers = _signed(body)
    assert _post(api, body, key="s1", **headers).status_code == 202
    resp = _post(api, body, key="s2", **headers)
    assert resp.status_code == 401 and code(resp) == "replayed"


def test_optional_signature_is_still_verified_when_sent(api):
    body = json.dumps(OPEN).encode()
    resp = _post(api, body, HTTP_X_WS_TIMESTAMP=str(int(time.time())), HTTP_X_WS_SIGNATURE="sha256=00")
    assert resp.status_code == 401 and code(resp) == "bad_signature"


@pytest.mark.parametrize("key", ["", "con espacio", "x" * 121, "ñ"])
def test_400_idempotency_key_required(api, key):
    resp = _post(api, OPEN, key=key)
    assert resp.status_code == 400 and code(resp) == "idempotency_key_required"


@pytest.mark.parametrize(
    ("doc", "fragment"),
    [
        (b"no-json", "objeto JSON"),
        ([1, 2], "objeto JSON"),
        ({"type": "nope", "data": {}}, "type"),
        ({"type": "note.create", "data": []}, "data"),
        ({"type": "note.create", "data": {"conversation_id": "1", "body": ""}}, "conversation_id"),
        ({"type": "conversation.open", "data": {"customer": "x", "message": "hola"}}, "customer"),
        ({"type": "conversation.open", "data": {"customer": {"name": "A"}, "message": "m", "priority": 9}}, "priority"),
        ({"type": "alert.raise", "data": {"kind": "k", "severity": "panic", "message": "m"}}, "severity"),
        ({"type": "alert.raise", "data": {"kind": "k", "severity": "info", "message": "m", "data": 1}}, "data.data"),
        ({**OPEN, "callback_url": "ftp://x"}, "callback_url"),
        ({**OPEN, "callback_url": "https://u:p@x.com/"}, "callback_url"),
    ],
)
def test_422_invalid_envelope_lists_errors(api, doc, fragment):
    resp = _post(api, doc)
    assert resp.status_code == 422 and code(resp) == "invalid_envelope"
    assert fragment in json.dumps(resp.json(), ensure_ascii=False)


def test_unknown_keys_are_ignored(api):
    assert _post(api, {**OPEN, "extra": True, "data": {**OPEN["data"], "otro": 1}}).status_code == 202


# ------------------------------------------------------------------ idempotencia
def test_duplicate_returns_200_with_same_id_and_conflict_on_other_type(api, run_tasks):
    first = run_tasks(api, OPEN, key="dup")
    assert first.status_code == 202
    again = run_tasks(api, OPEN, key="dup")
    assert again.status_code == 200 and again.json()["request_id"] == first.json()["request_id"]
    assert Conversation.objects.count() == 1
    other = _post(api, {"type": "alert.raise", "data": {"kind": "k", "severity": "info", "message": "m"}}, key="dup")
    assert other.status_code == 409 and code(other) == "idempotency_conflict"


def test_accept_race_returns_original(integ, monkeypatch):
    env = ingest.Envelope(type="note.create", data={}, callback_url="")
    original = InboundRequest.objects.create(integration=integ, idempotency_key="r", type="note.create")
    calls = iter([None, original])
    monkeypatch.setattr(ingest, "_existing", lambda *a: next(calls))
    req, created = ingest.accept(integ, key="r", envelope=env)
    assert req == original and not created


def test_accept_does_no_external_io_and_few_queries(api, monkeypatch):
    monkeypatch.setattr(ingest, "enqueue", lambda request_id: True)
    _post(api, OPEN, key="warm")  # calienta caché de conteo y last_used_at
    with CaptureQueriesContext(connection) as ctx:
        assert _post(api, OPEN, key="q").status_code == 202
    real = [q for q in ctx.captured_queries if "SAVEPOINT" not in q["sql"]]
    assert len(real) <= 6, [q["sql"] for q in real]


# ------------------------------------------------------------------ procesamiento
def test_conversation_open_goes_straight_to_queue_without_bot(api, run_tasks, integ):
    resp = run_tasks(api, OPEN)
    req = InboundRequest.objects.get(public_id=resp.json()["request_id"])
    assert req.status == "done" and req.attempts == 1
    conv = Conversation.objects.get(pk=req.result["conversation_id"])
    assert conv.status == Conversation.Status.QUEUED and conv.priority == 2
    assert conv.escalation_reason == "Abierto desde slack-ops"
    assert conv.context["source"] == f"integration:{integ.id}"
    bodies = list(conv.messages.values_list("sender_type", "body"))
    assert ("customer", "Mi pedido no llega") in bodies
    assert not [b for s, b in bodies if s == "bot" and "asesor" not in b]  # sin menú ni bienvenida
    assert ConversationEvent.objects.filter(conversation=conv, kind="integration.opened").exists()


def test_conversation_open_retry_reuses_case(integ):
    req = InboundRequest.objects.create(
        integration=integ, idempotency_key="z", type="conversation.open", payload={"data": OPEN["data"]}
    )
    first = handlers.conversation_open(req)
    second = handlers.conversation_open(req)
    assert first == second and Conversation.objects.count() == 1
    assert Message.objects.filter(sender_type="customer").count() == 1


def test_note_create_done_and_not_found(api, run_tasks):
    conv_id = InboundRequest.objects.get(public_id=run_tasks(api, OPEN).json()["request_id"]).result["conversation_id"]
    ok = run_tasks(api, {"type": "note.create", "data": {"conversation_id": conv_id, "body": "Revisar"}}, key="n1")
    req = InboundRequest.objects.get(public_id=ok.json()["request_id"])
    assert req.status == "done"
    note = Message.objects.get(pk=req.result["message_id"])
    assert note.visibility == "internal" and note.body == "[slack-ops] Revisar"
    bad = run_tasks(api, {"type": "note.create", "data": {"conversation_id": 999999, "body": "x"}}, key="n2")
    req = InboundRequest.objects.get(public_id=bad.json()["request_id"])
    assert req.status == "failed" and req.error_code == "conversation_not_found"


def test_alert_raise_creates_external_alert(api, run_tasks, integ):
    doc = {"type": "alert.raise", "data": {"kind": "disk", "severity": "critical", "message": "Disco 95 %"}}
    req = InboundRequest.objects.get(public_id=run_tasks(api, doc).json()["request_id"])
    alert = Alert.objects.get(pk=req.result["alert_id"])
    assert alert.kind == "external.disk" and alert.source == f"integration:{integ.id}"
    assert alert.auto_resolvable is False


def test_status_endpoint_scoped_to_integration_and_scope(api, run_tasks, integ):
    request_id = run_tasks(api, OPEN).json()["request_id"]
    resp = api.get(f"/api/v1/hooks/requests/{request_id}/")
    assert resp.status_code == 200 and resp.json()["status"] == "done"
    assert set(resp.json()) == {
        "request_id",
        "type",
        "status",
        "result",
        "error_code",
        "received_at",
        "finished_at",
        "callback_status",
    }
    other = Integration.objects.create(name="otra", signing_secret="x")
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens.issue_token(other, scopes=['requests:read']).token}")
    assert client.get(f"/api/v1/hooks/requests/{request_id}/").status_code == 404
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens.issue_token(integ, scopes=['hooks:write']).token}")
    assert code(client.get(f"/api/v1/hooks/requests/{request_id}/")) == "insufficient_scope"


def _req(integ, type_="note.create", data=None, **kw):
    return InboundRequest.objects.create(
        integration=integ,
        idempotency_key=f"k{InboundRequest.objects.count()}",
        type=type_,
        payload={"data": data or {}},
        **kw,
    )


def test_process_is_effect_once_for_final_requests(integ):
    req = _req(integ, status="done")
    assert tasks._process(req.id) == "skipped"
    assert tasks._process(424242) == "skipped"


def test_unknown_type_and_unexpected_error_fail_without_retry(integ, monkeypatch):
    req = _req(integ, type_="legacy.type")
    tasks.process_inbound.apply(args=[req.id])
    req.refresh_from_db()
    assert (req.status, req.error_code) == ("failed", "unknown_type")

    def boom(r):
        raise KeyError("x")

    monkeypatch.setitem(handlers._REGISTRY, "boom", handlers.HandlerSpec("boom", boom, lambda d: []))
    req = _req(integ, type_="boom")
    tasks.process_inbound.apply(args=[req.id])
    req.refresh_from_db()
    assert (req.status, req.error_code, req.attempts) == ("failed", "internal_error", 1)


def test_transient_errors_retry_then_fail_with_alert(integ, monkeypatch):
    calls = []

    def flaky(r):
        calls.append(1)
        raise TransientError("Wuala 503")

    monkeypatch.setitem(handlers._REGISTRY, "flaky", handlers.HandlerSpec("flaky", flaky, lambda d: []))
    req = _req(integ, type_="flaky")
    tasks.process_inbound.apply(args=[req.id])
    req.refresh_from_db()
    assert len(calls) == 4  # 1 + PROCESS_RETRIES (3)
    assert (req.status, req.error_code) == ("failed", "upstream_unavailable")
    assert Alert.objects.filter(kind="inbound.upstream_unavailable").exists()


def test_pending_result_defers_without_closing(integ, monkeypatch):
    monkeypatch.setitem(
        handlers._REGISTRY,
        "wait",
        handlers.HandlerSpec("wait", lambda r: handlers.Pending({"execution": "pending_approval"}), lambda d: []),
    )
    req = _req(integ, type_="wait")
    assert tasks._process(req.id) == "pending_approval"
    req.refresh_from_db()
    assert req.status == "processing" and req.awaiting_approval and req.result["execution"] == "pending_approval"
    assert tasks._process(req.id) == "skipped"
    inbox.finish(req.id, status="done", result={"execution": "executed"})
    req.refresh_from_db()
    assert req.status == "done" and not req.awaiting_approval


def test_finish_is_idempotent(integ):
    req = _req(integ)
    inbox.finish(req.id, status="done", result={"a": 1})
    inbox.finish(req.id, status="failed", error_code="x")
    req.refresh_from_db()
    assert req.status == "done" and req.result == {"a": 1}


# ------------------------------------------------------------------ broker caído
def test_broker_down_still_202_alerts_and_requeue_recovers(api, run_tasks, monkeypatch):
    monkeypatch.setattr(dispatch, "_broker_down", False)
    original = tasks.process_inbound.apply_async

    def down(*a, **kw):
        raise ConnectionError("broker caído")

    monkeypatch.setattr(tasks.process_inbound, "apply_async", down)
    resp = run_tasks(api, OPEN)
    assert resp.status_code == 202
    req = InboundRequest.objects.get(public_id=resp.json()["request_id"])
    assert req.status == "accepted"
    assert Alert.objects.get(kind="broker.down").status == "open"

    monkeypatch.setattr(tasks.process_inbound, "apply_async", original)
    assert tasks.requeue_stale_inbound() == 0  # aún no tiene 60 s
    InboundRequest.objects.filter(pk=req.pk).update(received_at=timezone.now() - timedelta(seconds=61))
    assert tasks.requeue_stale_inbound() == 1
    req.refresh_from_db()
    assert req.status == "done"
    assert Alert.objects.get(kind="broker.down").status == "resolved"


# ------------------------------------------------------------------ retención y reproceso
def test_purge_in_batches_keeps_metadata_and_recent(integ):
    old = timezone.now() - timedelta(days=31)
    for i in range(5):
        r = _req(integ, data={"secret": i}, status="done", result={"x": i})
        InboundRequest.objects.filter(pk=r.pk).update(received_at=old)
    pending = _req(integ, data={"y": 1})
    InboundRequest.objects.filter(pk=pending.pk).update(received_at=old)
    recent = _req(integ, data={"z": 1}, status="done")
    assert inbox.purge(batch=2) == 5
    assert InboundRequest.objects.filter(purged_at__isnull=False, payload={}, result={}).count() == 5
    pending.refresh_from_db()
    recent.refresh_from_db()
    assert pending.payload and recent.payload
    assert tasks.purge_integration_data() == {"inbound": 0, "alerts": 0}


def test_reprocess_command_only_failed(integ, capsys):
    failed = _req(integ, type_="note.create", data={"conversation_id": 1, "body": "x"}, status="failed")
    done = _req(integ, status="done")
    with pytest.raises(Exception):  # noqa: B017 - CommandError por el `done`
        call_command("reprocess_inbound", str(failed.public_id), str(done.public_id))
    out = capsys.readouterr()
    assert "encolado" in out.out and "Solo se reprocesa" in out.err
    failed.refresh_from_db()
    assert failed.status == "failed" and failed.error_code == "conversation_not_found"
    InboundRequest.objects.filter(pk=failed.pk).update(purged_at=timezone.now())
    with pytest.raises(ValueError):
        inbox.reset_for_reprocess(failed.public_id)
