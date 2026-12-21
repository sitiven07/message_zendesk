"""U1 — resiliencia ampliada: full jitter, bulkhead, hooks de circuito y de broker (P-RES-01..03)."""

import pytest
from django.core.cache import cache
from hypothesis import given
from hypothesis import strategies as st

from apps.conversations import dispatch
from apps.integrations import resilience
from apps.integrations.resilience import (
    Bulkhead,
    CircuitBreaker,
    CircuitOpen,
    RateLimiter,
    TransientError,
    for_provider,
    full_jitter,
    guarded_call,
)


# ------------------------------------------------------------------ full jitter (PBT)
@given(
    attempt=st.integers(min_value=-3, max_value=40),
    base=st.floats(min_value=0, max_value=10, allow_nan=False),
    cap=st.floats(min_value=0, max_value=120, allow_nan=False),
    r=st.floats(min_value=0, max_value=1, exclude_max=True),
)
def test_full_jitter_always_within_bounds(attempt, base, cap, r):
    delay = full_jitter(attempt, base=base, cap=cap, rand=lambda: r)
    assert 0 <= delay <= min(cap, base * 2 ** max(0, attempt)) + 1e-9


def test_full_jitter_uses_whole_range():
    assert full_jitter(3, base=1, cap=100, rand=lambda: 0.0) == 0
    assert full_jitter(3, base=1, cap=100, rand=lambda: 0.5) == 4  # 0.5 · 8
    assert full_jitter(10, base=1, cap=30, rand=lambda: 0.5) == 15  # tope


# ------------------------------------------------------------------ bulkhead
def test_bulkhead_limits_concurrency_and_fails_fast():
    a, b, c = (Bulkhead("p", 2, rand=lambda n: 0) for _ in range(3))
    a.acquire()
    b.acquire()
    with pytest.raises(TransientError, match="bulkhead lleno"):
        c.acquire()
    a.release()
    c.acquire()  # se liberó un cupo
    b.release()
    c.release()


def test_bulkhead_context_manager_releases_on_error():
    with pytest.raises(ValueError), Bulkhead("ctx", 1):
        raise ValueError("boom")
    with Bulkhead("ctx", 1):  # el cupo volvió
        pass


def test_bulkhead_slot_expires_if_worker_dies():
    dead = Bulkhead("dead", 1, ttl=60)
    dead.acquire()  # nunca se libera (worker muerto)
    cache.delete("bh:dead:0")  # simula el vencimiento del TTL
    Bulkhead("dead", 1).acquire()


def test_bulkhead_releases_only_own_slot():
    owner = Bulkhead("own", 1)
    owner.acquire()
    cache.set("bh:own:0", "otro-token")  # el cupo caducó y otro worker lo tomó
    owner.release()
    assert cache.get("bh:own:0") == "otro-token"
    owner.release()  # segunda liberación: sin efecto


def test_bulkhead_rejects_invalid_limit():
    with pytest.raises(ValueError):
        Bulkhead("x", 0)


def test_for_provider_returns_three_protections(settings):
    limiter, breaker, bulkhead = for_provider("wuala")
    assert isinstance(limiter, RateLimiter) and isinstance(breaker, CircuitBreaker)
    assert bulkhead.limit == settings.INTEGRATION_PLATFORM["BULKHEAD"]["wuala"]
    assert for_provider("slack")[0].limit == 1
    assert for_provider("anthropic")[2].limit == settings.INTEGRATION_PLATFORM["BULKHEAD"]["anthropic"]
    assert resilience.provider_rate("desconocido") == "20/s"


def test_guarded_call_order_and_release():
    breaker = CircuitBreaker("g", failures=1, cooldown=30)
    limiter = RateLimiter("g", "100/s")
    bulkhead = Bulkhead("g", 1)
    assert guarded_call(breaker, limiter, bulkhead, lambda: 42) == 42
    assert cache.get("bh:g:0") is None  # cupo liberado
    breaker.on_failure()  # circuito abierto: no consume cupo ni llama
    with pytest.raises(CircuitOpen):
        guarded_call(breaker, limiter, bulkhead, lambda: pytest.fail("no debe llamar"))


def test_guarded_call_returns_halfopen_probe_when_bulkhead_full():
    clock = [1000.0]
    breaker = CircuitBreaker("hp", failures=1, cooldown=30, clock=lambda: clock[0])
    breaker.on_failure()
    clock[0] += 31  # pasa el enfriamiento → half_open
    busy = Bulkhead("hp", 1)
    busy.acquire()
    with pytest.raises(TransientError):
        guarded_call(breaker, RateLimiter("hp", "100/s"), Bulkhead("hp", 1), lambda: None)
    assert cache.get("cb:hp:probe") is None  # la sonda se devolvió


# ------------------------------------------------------------------ hooks del circuito
@pytest.fixture
def breaker_hooks(monkeypatch):
    opened, closed = [], []
    monkeypatch.setattr(resilience, "_OPEN_HOOKS", [opened.append])
    monkeypatch.setattr(resilience, "_CLOSE_HOOKS", [closed.append])
    return opened, closed


def test_breaker_hooks_fire_on_transitions(breaker_hooks):
    opened, closed = breaker_hooks
    clock = [0.0]
    cb = CircuitBreaker("h", failures=2, cooldown=10, clock=lambda: clock[0])
    cb.on_failure()
    assert opened == []
    cb.on_failure()
    assert opened == ["h"]
    clock[0] = 11
    cb.before_call()  # half_open
    cb.on_failure()  # vuelve a open: no es una caída nueva
    assert opened == ["h"]
    clock[0] = 30
    cb.before_call()
    cb.on_success()
    assert closed == ["h"]
    cb.on_success()  # ya cerrado: sin evento
    assert closed == ["h"]


def test_breaker_hook_errors_never_break_the_call(monkeypatch):
    def boom(provider):
        raise RuntimeError("hook roto")

    monkeypatch.setattr(resilience, "_OPEN_HOOKS", [boom])
    cb = CircuitBreaker("safe", failures=1, cooldown=10)
    cb.on_failure()  # no lanza
    assert cb.state == "open"


def test_hook_registration_is_idempotent(monkeypatch):
    monkeypatch.setattr(resilience, "_OPEN_HOOKS", [])
    monkeypatch.setattr(resilience, "_CLOSE_HOOKS", [])

    def hook(p):
        return None

    resilience.on_breaker_open(hook)
    resilience.on_breaker_open(hook)
    resilience.on_breaker_close(hook)
    resilience.on_breaker_close(hook)
    assert [hook] == resilience._OPEN_HOOKS and [hook] == resilience._CLOSE_HOOKS


# ------------------------------------------------------------------ hooks de broker
class FakeTask:
    name = "fake.task"

    def __init__(self, fail=False):
        self.fail = fail
        self.calls = []

    def apply_async(self, args=(), kwargs=None, **options):
        if self.fail:
            raise ConnectionError("broker caído")
        self.calls.append((args, kwargs, options))
        return "ok"


def test_safe_delay_fires_down_then_up_once(monkeypatch):
    down, up = [], []
    monkeypatch.setattr(dispatch, "_DOWN_HOOKS", [lambda name, exc: down.append(name)])
    monkeypatch.setattr(dispatch, "_UP_HOOKS", [lambda: up.append(1)])
    monkeypatch.setattr(dispatch, "_broker_down", False)
    fallback = []
    assert dispatch.safe_delay(FakeTask(fail=True), 1, on_fail=lambda: fallback.append(1)) is None
    assert down == ["fake.task"] and fallback == [1]
    task = FakeTask()
    assert dispatch.safe_delay(task, 1, queue="ingest") == "ok"
    assert dispatch.safe_delay(task, 2) == "ok"
    assert up == [1]  # solo la primera vez tras la caída
    assert task.calls[0][2] == {"queue": "ingest"} and task.calls[1][2] == {}


def test_broker_hook_errors_are_swallowed(monkeypatch):
    def boom(*a):
        raise RuntimeError("x")

    monkeypatch.setattr(dispatch, "_DOWN_HOOKS", [boom])
    monkeypatch.setattr(dispatch, "_broker_down", False)
    assert dispatch.safe_delay(FakeTask(fail=True)) is None


def test_broker_hook_registration_is_idempotent(monkeypatch):
    monkeypatch.setattr(dispatch, "_DOWN_HOOKS", [])
    monkeypatch.setattr(dispatch, "_UP_HOOKS", [])

    def hook(*a):
        return None

    for _ in range(2):
        dispatch.on_broker_down(hook)
        dispatch.on_broker_up(hook)
    assert [hook] == dispatch._DOWN_HOOKS and [hook] == dispatch._UP_HOOKS


# ------------------------------------------------------------------ run_resilient ampliado
class InlineTask:
    class request:  # noqa: N801 - imita task.request de Celery
        is_eager = True
        called_directly = True
        retries = 0


def test_run_resilient_only_retries_selected_errors():
    calls = []

    def fn():
        calls.append(1)
        raise KeyError("permanente")

    with pytest.raises(KeyError):
        dispatch.run_resilient(
            InlineTask, fn, on_exhausted=lambda: None, label="t", retries=3, base=0, cap=0, retry_on=(TransientError,)
        )
    assert calls == [1]


def test_run_resilient_custom_retries_then_exhausted():
    calls, exhausted = [], []

    def fn():
        calls.append(1)
        raise TransientError("t")

    result = dispatch.run_resilient(
        InlineTask, fn, on_exhausted=lambda: exhausted.append(1), label="t", retries=2, base=0, cap=0
    )
    assert result == "escalated" and len(calls) == 3 and exhausted == [1]
