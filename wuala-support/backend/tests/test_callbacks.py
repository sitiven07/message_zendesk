"""U1 — callbacks firmados (BR-CB-01..04): SSRF, IP fijada, reintentos y agotamiento."""

import json

import httpx
import pytest

from apps.alerts.models import Alert
from apps.integrations import callbacks, inbox, signing, tasks
from apps.integrations.models import InboundRequest, Integration
from apps.integrations.resilience import TransientError

pytestmark = pytest.mark.django_db

PUBLIC = "93.184.216.34"


def resolver(*ips):
    return lambda host, port: list(ips)


@pytest.fixture
def integ():
    return Integration.objects.create(name="crm", signing_secret="cb-secret")


@pytest.fixture
def req(integ):
    return InboundRequest.objects.create(
        integration=integ,
        idempotency_key="c1",
        type="note.create",
        callback_url="https://hooks.example.com/cb?x=1",
        status="done",
        result={"message_id": 7},
        callback_status="pending",
    )


@pytest.fixture
def https_only(settings):
    settings.INTEGRATION_PLATFORM = {**settings.INTEGRATION_PLATFORM, "CALLBACK_REQUIRE_HTTPS": True}


# ------------------------------------------------------------------ SSRF
@pytest.mark.parametrize(
    "ip",
    [
        "127.0.0.1",
        "10.0.0.5",
        "172.16.3.4",
        "192.168.1.1",
        "169.254.169.254",
        "0.0.0.0",
        "224.0.0.1",
        "::1",
        "fe80::1",
        "fc00::1",
        "::ffff:127.0.0.1",
        "::ffff:10.1.2.3",
        "100.64.0.1",
        "240.0.0.1",
    ],
)
def test_non_public_ips_are_rejected(ip):
    with pytest.raises(callbacks.UnsafeURL):
        callbacks.assert_safe_url("https://evil.example.com/", resolver=resolver(ip))


def test_any_private_ip_among_several_rejects():
    with pytest.raises(callbacks.UnsafeURL):
        callbacks.assert_safe_url("https://mix.example.com/", resolver=resolver(PUBLIC, "10.0.0.1"))


def test_public_ip_is_returned_for_pinning():
    assert callbacks.assert_safe_url("https://ok.example.com:8443/x", resolver=resolver(PUBLIC)) == (
        "ok.example.com",
        PUBLIC,
        8443,
    )


def test_https_required_outside_local(https_only):
    with pytest.raises(callbacks.UnsafeURL):
        callbacks.assert_safe_url("http://ok.example.com/", resolver=resolver(PUBLIC))


@pytest.mark.parametrize("url", ["ftp://x.com/", "https://u:p@x.com/", "https:///nohost", ""])
def test_bad_urls(url):
    with pytest.raises(callbacks.UnsafeURL):
        callbacks.assert_safe_url(url, resolver=resolver(PUBLIC))


def test_unresolvable_host():
    with pytest.raises(callbacks.UnsafeURL):
        callbacks.assert_safe_url("https://x.example.com/", resolver=resolver())


def test_allow_list_only_in_local(settings):
    settings.INTEGRATION_PLATFORM = {**settings.INTEGRATION_PLATFORM, "CALLBACK_ALLOW_HOSTS": ["127.0.0.1"]}
    assert callbacks.assert_safe_url("http://127.0.0.1:9000/cb", resolver=resolver("127.0.0.1"))[1] == "127.0.0.1"
    settings.INTEGRATION_PLATFORM = {**settings.INTEGRATION_PLATFORM, "CALLBACK_REQUIRE_HTTPS": True}
    with pytest.raises(callbacks.UnsafeURL):
        callbacks.assert_safe_url("https://127.0.0.1:9000/cb", resolver=resolver("127.0.0.1"))


def test_system_resolver_failure_is_transient():
    with pytest.raises(TransientError):
        callbacks.system_resolver("no-existe.invalid", 443)


# ------------------------------------------------------------------ envío
def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)


def test_post_signed_pins_ip_sends_host_sni_and_valid_signature(req):
    seen = {}

    def handler(request):
        seen["req"] = request
        return httpx.Response(204)

    assert callbacks.post_signed(req, resolver=resolver(PUBLIC), client=_client(handler), now=1_800_000_000) == 204
    sent = seen["req"]
    assert sent.url.host == PUBLIC and sent.url.path == "/cb" and sent.url.query == b"x=1"
    assert sent.headers["Host"] == "hooks.example.com"
    assert sent.extensions["sni_hostname"] == "hooks.example.com"
    assert sent.headers["X-WS-Request-Id"] == str(req.public_id)
    signing.verify(
        "cb-secret", sent.headers["X-WS-Timestamp"], sent.content, sent.headers["X-WS-Signature"], now=1_800_000_000
    )
    body = json.loads(sent.content)
    assert set(body) == {"request_id", "type", "status", "result", "error_code", "finished_at"}


def test_ipv6_is_bracketed():
    assert callbacks._pinned_url("https://h.com/a", "2606:4700::1", 443) == "https://[2606:4700::1]:443/a"


def test_redirects_are_not_followed(req):
    resp = httpx.Response(302, headers={"Location": "http://169.254.169.254/"})
    with pytest.raises(callbacks.CallbackRejected):
        callbacks.post_signed(req, resolver=resolver(PUBLIC), client=_client(lambda r: resp))


@pytest.mark.parametrize("status", [429, 500, 503])
def test_retryable_statuses(req, status):
    with pytest.raises(TransientError):
        callbacks.post_signed(req, resolver=resolver(PUBLIC), client=_client(lambda r: httpx.Response(status)))


def test_network_error_is_transient(req):
    def boom(request):
        raise httpx.ConnectError("x")

    with pytest.raises(TransientError):
        callbacks.post_signed(req, resolver=resolver(PUBLIC), client=_client(boom))


def test_large_response_is_truncated(req):
    big = httpx.Response(200, content=b"x" * (200 * 1024))
    assert callbacks.post_signed(req, resolver=resolver(PUBLIC), client=_client(lambda r: big)) == 200


# ------------------------------------------------------------------ tarea
def test_deliver_retries_then_exhausts_with_alert(req, monkeypatch):
    calls = []

    def flaky(r, **kw):
        calls.append(1)
        raise TransientError("503")

    monkeypatch.setattr(callbacks, "post_signed", flaky)
    tasks.deliver_callback.apply(args=[req.id])
    req.refresh_from_db()
    assert len(calls) == 6  # 1 + CALLBACK_RETRIES (5)
    assert req.callback_status == "exhausted" and req.callback_attempts == 6
    alert = Alert.objects.get(kind="callback.exhausted")
    assert alert.source == f"integration:{req.integration_id}" and alert.severity == "warning"


def test_deliver_4xx_is_permanent(req, monkeypatch):
    def reject(r, **kw):
        raise callbacks.CallbackRejected(400)

    monkeypatch.setattr(callbacks, "post_signed", reject)
    assert tasks.deliver_callback.apply(args=[req.id]).get() == "exhausted"
    req.refresh_from_db()
    assert req.callback_status == "exhausted" and req.callback_attempts == 1


def test_deliver_success_and_skip_when_not_pending(req, monkeypatch):
    monkeypatch.setattr(callbacks, "post_signed", lambda r, **kw: 200)
    assert tasks.deliver_callback.apply(args=[req.id]).get() == "delivered"
    req.refresh_from_db()
    assert req.callback_status == "delivered"
    assert tasks.deliver_callback.apply(args=[req.id]).get() == "skipped"


def test_finish_enqueues_callback_after_commit(integ, monkeypatch, django_capture_on_commit_callbacks):
    sent = []
    monkeypatch.setattr(callbacks, "post_signed", lambda r, **kw: sent.append(r.id) or 200)
    r = InboundRequest.objects.create(
        integration=integ, idempotency_key="f", type="x", callback_url="https://h.example.com/"
    )
    with django_capture_on_commit_callbacks(execute=True):
        inbox.finish(r.id, status="done", result={})
    r.refresh_from_db()
    assert sent == [r.id] and r.callback_status == "delivered"
