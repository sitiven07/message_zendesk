"""Resiliencia de llamadas salientes: rate limit, circuit breaker, reintentos solo en lecturas."""

import httpx
import pytest

from apps.integrations.openapi import OpenAPIClient
from apps.integrations.resilience import (
    CircuitBreaker,
    CircuitOpen,
    IntegrationError,
    NotFound,
    RateLimited,
    RateLimiter,
    TransientError,
    backoff_delay,
    parse_rate,
    parse_retry_after,
    retry_reads,
)

SPEC = {
    "paths": {
        "/orders/{orderId}": {
            "get": {
                "operationId": "getOrder",
                "parameters": [{"name": "orderId", "in": "path", "required": True}],
            }
        },
        "/orders/{orderId}/cancel": {
            "post": {
                "operationId": "cancelOrder",
                "parameters": [{"name": "orderId", "in": "path", "required": True}],
            }
        },
    }
}


class FakeClock:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


def scripted(*responses):
    """Transporte que responde en orden y registra las peticiones."""
    calls = []
    queue = list(responses)

    def handler(request):
        calls.append(request)
        item = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(item, Exception):
            raise item
        return item

    return httpx.MockTransport(handler), calls


def client(transport, provider="t", **kw):
    return OpenAPIClient(SPEC, base_url="http://api.test", transport=transport, provider=provider, **kw)


# ------------------------------------------------------------------ utilidades
def test_parse_rate():
    assert parse_rate("10/s") == (10, 1.0)
    assert parse_rate("60/min") == (60, 60.0)
    for bad in ("x/s", "10/day", "0/s", "10"):
        with pytest.raises(ValueError):
            parse_rate(bad)


def test_parse_retry_after():
    assert parse_retry_after("3") == 3.0
    assert parse_retry_after(None) is None
    assert parse_retry_after("basura") is None
    assert parse_retry_after("Wed, 21 Oct 2015 07:28:00 GMT") == 0.0  # fecha pasada


def test_backoff_capped_and_retry_after_wins():
    for attempt in range(10):
        assert 0 <= backoff_delay(attempt, base=0.5, cap=5) <= 5
    assert backoff_delay(0, base=0.5, cap=5, retry_after=2) == 2
    assert backoff_delay(0, base=0.5, cap=5, retry_after=120) == 5


# ------------------------------------------------------------------ rate limiter
def test_rate_limiter_blocks_over_limit_then_waits_next_window():
    clock = FakeClock(1000.2)
    slept = []

    def sleep(s):
        slept.append(s)
        clock.t += s

    rl = RateLimiter("p", "2/s", sleep=sleep, clock=clock)
    rl.acquire()
    rl.acquire()
    rl.acquire()  # 3ª → espera a la siguiente ventana
    assert slept and slept[0] == pytest.approx(0.8)


def test_rate_limiter_raises_when_wait_too_long():
    rl = RateLimiter("p2", "1/min", max_wait=1.0, sleep=lambda s: None, clock=FakeClock(0))
    rl.acquire()
    with pytest.raises(RateLimited):
        rl.acquire()


# ------------------------------------------------------------------ circuit breaker
def test_circuit_breaker_transitions():
    clock = FakeClock()
    cb = CircuitBreaker("cb", failures=3, cooldown=30, clock=clock)
    for _ in range(3):
        cb.before_call()
        cb.on_failure()
    assert cb.state == "open"
    with pytest.raises(CircuitOpen):
        cb.before_call()
    clock.t += 30
    cb.before_call()  # pasa a half_open y deja UNA prueba
    assert cb.state == "half_open"
    with pytest.raises(CircuitOpen):
        cb.before_call()  # segunda prueba concurrente rechazada
    cb.on_failure()  # la prueba falla → abre de nuevo
    assert cb.state == "open"
    clock.t += 30
    cb.before_call()
    cb.on_success()
    assert cb.state == "closed"
    cb.before_call()


def test_success_resets_failure_count():
    cb = CircuitBreaker("cb2", failures=2, cooldown=30)
    cb.on_failure()
    cb.on_success()
    cb.on_failure()
    assert cb.state == "closed"


# ------------------------------------------------------------------ retry_reads
def test_retry_reads_retries_only_transient():
    attempts = []

    def flaky():
        attempts.append(1)
        if len(attempts) < 3:
            raise TransientError("503")
        return "ok"

    assert retry_reads(flaky, retries=2, base=0, cap=0, sleep=lambda s: None) == "ok"
    assert len(attempts) == 3

    def broken():
        raise IntegrationError("400")

    with pytest.raises(IntegrationError):
        retry_reads(broken, retries=2, base=0, cap=0, sleep=lambda s: None)


# ------------------------------------------------------------------ cliente OpenAPI
def test_get_retries_503_then_succeeds():
    transport, calls = scripted(httpx.Response(503), httpx.Response(200, json={"id": "A1"}))
    with client(transport) as c:
        assert c.call("getOrder", {"orderId": "A1"}) == {"id": "A1"}
    assert len(calls) == 2


def test_get_gives_up_after_max_retries():
    transport, calls = scripted(httpx.Response(503))
    with client(transport) as c, pytest.raises(TransientError):
        c.call("getOrder", {"orderId": "A1"})
    assert len(calls) == 3  # 1 + 2 reintentos


def test_429_respects_retry_after(monkeypatch, settings):
    settings.INTEGRATIONS = {**settings.INTEGRATIONS, "RETRY_MAX_SECONDS": 5}
    slept = []
    monkeypatch.setattr("apps.integrations.resilience.time.sleep", slept.append)
    transport, calls = scripted(httpx.Response(429, headers={"Retry-After": "2"}), httpx.Response(200, json={}))
    with client(transport) as c:
        c.call("getOrder", {"orderId": "A1"})
    assert slept == [2.0] and len(calls) == 2


def test_post_never_retried_and_sends_idempotency_key():
    transport, calls = scripted(httpx.Response(503))
    with client(transport) as c, pytest.raises(TransientError):
        c.call("cancelOrder", {"orderId": "A1"}, {"reason": "x"}, idempotency_key="corr:1:1:1")
    assert len(calls) == 1
    assert calls[0].headers["Idempotency-Key"] == "corr:1:1:1"


def test_get_does_not_send_idempotency_key():
    transport, calls = scripted(httpx.Response(200, json={}))
    with client(transport) as c:
        c.call("getOrder", {"orderId": "A1"}, idempotency_key="k")
    assert "Idempotency-Key" not in calls[0].headers


def test_network_errors_are_transient_and_open_circuit():
    transport, calls = scripted(httpx.ConnectTimeout("lento"))
    breaker = CircuitBreaker("net", failures=3, cooldown=30)
    with client(transport, breaker=breaker) as c:
        with pytest.raises(TransientError):
            c.call("getOrder", {"orderId": "A1"})  # 3 intentos → 3 fallos → abre
        assert breaker.state == "open"
        with pytest.raises(CircuitOpen):
            c.call("getOrder", {"orderId": "A1"})
    assert len(calls) == 3


def test_4xx_is_not_a_provider_failure():
    transport, _ = scripted(httpx.Response(404))
    breaker = CircuitBreaker("nf", failures=1, cooldown=30)
    with client(transport, breaker=breaker) as c, pytest.raises(NotFound):
        c.call("getOrder", {"orderId": "A1"})
    assert breaker.state == "closed"


def test_invalid_json_and_unknown_operation():
    transport, _ = scripted(httpx.Response(200, content=b"<html>"))
    with client(transport) as c:
        with pytest.raises(IntegrationError, match="JSON"):
            c.call("getOrder", {"orderId": "A1"})
        with pytest.raises(IntegrationError, match="desconocido"):
            c.call("nope")
        with pytest.raises(IntegrationError, match="faltan"):
            c.call("getOrder", {})


# ------------------------------------------------------------------ proveedor de IA
def test_ai_provider_retries_transient_then_falls_back(monkeypatch, settings):
    from types import SimpleNamespace

    from apps.knowledge import ai

    settings.AI = {**settings.AI, "PROVIDER": "anthropic", "API_KEY": "k", "RETRIES": 1, "TIMEOUT": 1}
    calls = []

    def fake_request(http, *a):
        calls.append(1)
        return httpx.Response(529 if len(calls) == 1 else 200, json={"content": [{"text": "Hola desde IA"}]})

    monkeypatch.setattr(ai, "_anthropic_request", fake_request)
    article = SimpleNamespace(id=1, title="T", body="Artículo")
    topic = SimpleNamespace(name="tema", category=SimpleNamespace(name="cat"))
    text, meta = ai.compose(article, topic, "hola")
    assert text == "Hola desde IA" and len(calls) == 2 and meta["ai"]

    monkeypatch.setattr(ai, "_anthropic_request", lambda *a: httpx.Response(503))
    text, meta = ai.compose(article, topic, "hola")
    assert text == "Artículo" and "ai" not in meta  # degradación: responde con el artículo
