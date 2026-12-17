"""U1 — utilidades transversales: caché anti-estampida, métricas O(1), campo cifrado, ETag, máscara de logs."""

import pytest
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured
from hypothesis import given
from hypothesis import strategies as st

from config import fields, metrics
from config.cache import cached, etag_for, invalidate
from config.logging import redact


# ------------------------------------------------------------------ cached()
def test_cached_computes_once_while_fresh():
    calls = []
    clock = [100.0]

    def compute():
        calls.append(1)
        return len(calls)

    assert cached("k", 10, compute, clock=lambda: clock[0]) == 1
    assert cached("k", 10, compute, clock=lambda: clock[0]) == 1
    assert calls == [1]
    clock[0] = 111  # vencido → recalcula
    assert cached("k", 10, compute, clock=lambda: clock[0]) == 2


def test_cached_serves_stale_while_another_process_recomputes():
    clock = [100.0]
    cached("s", 10, lambda: "viejo", clock=lambda: clock[0])
    clock[0] = 200  # vencido
    cache.add("s:lock", 1, 10)  # otro proceso tiene el lock
    assert cached("s", 10, lambda: pytest.fail("no debe recalcular"), clock=lambda: clock[0]) == "viejo"


def test_cached_waits_for_first_value_then_degrades():
    cache.add("w:lock", 1, 10)  # otro proceso calcula y nunca termina
    sleeps = []
    assert cached("w", 10, lambda: "local", sleep=sleeps.append) == "local"
    assert len(sleeps) == 10  # esperó 200 ms en pasos de 20 ms


def test_cached_picks_up_value_written_while_waiting():
    cache.add("p:lock", 1, 10)

    def sleep(_):
        cache.set("p", {"v": "del-otro", "exp": 10**12}, 60)

    assert cached("p", 10, lambda: pytest.fail("no"), sleep=sleep) == "del-otro"


def test_stampede_n_readers_one_compute():
    """N lectores concurrentes simulados sobre clave vencida → 1 cálculo."""
    calls = []
    for _ in range(50):
        cached("n", 30, lambda: calls.append(1) or "v", sleep=lambda s: None)
    assert calls == [1]


def test_cached_releases_lock_on_error_and_invalidate():
    with pytest.raises(RuntimeError):
        cached("e", 10, lambda: (_ for _ in ()).throw(RuntimeError("x")))
    assert cache.get("e:lock") is None
    cached("i", 10, lambda: 1)
    invalidate("i")
    assert cache.get("i") is None


def test_etag_is_quoted_and_stable():
    assert etag_for("abc") == etag_for(b"abc")
    assert etag_for("abc").startswith('"') and len(etag_for("abc")) == 18
    assert etag_for("abc") != etag_for("abd")


# ------------------------------------------------------------------ métricas
def test_metrics_counters_and_window():
    now = 60 * 10_000
    for _ in range(3):
        metrics.incr("x", now=now)
    metrics.incr("x", 2, now=now - 60)  # minuto anterior
    metrics.incr("x", 5, now=now - 60 * 61)  # fuera de la ventana de 60 min
    snap = metrics.snapshot(["x", "y"], now=now)
    assert snap["counters"] == {"x": 5, "y": 0}


def test_metrics_latency_percentiles():
    now = 60 * 20_000
    for ms in [1] * 50 + [15] * 45 + [400] * 5:
        metrics.observe_latency("ing", ms, now=now)
    lat = metrics.snapshot([], ["ing", "vacio"], now=now)["latency_ms"]
    assert lat["ing"] == {"count": 100, "p50": 5, "p95": 20}
    assert lat["vacio"] == {"count": 0, "p50": None, "p95": None}


@given(st.floats(min_value=0, max_value=10_000, allow_nan=False))
def test_bucket_is_upper_bound(ms):
    bound = metrics.bucket_for(ms)
    assert bound in metrics.BUCKETS_MS
    assert ms <= bound or bound == metrics.BUCKETS_MS[-1]


def test_metrics_incr_race_on_first_key(monkeypatch):
    """Si otro proceso crea la clave entre incr y add, se vuelve a incrementar."""
    calls = {"incr": 0}
    real_incr = cache.incr

    def flaky_incr(key, n=1):
        calls["incr"] += 1
        if calls["incr"] == 1:
            cache.add(key, 0, 60)  # el "otro proceso" la creó
            raise ValueError("no existe")
        return real_incr(key, n)

    monkeypatch.setattr(cache, "incr", flaky_incr)
    metrics.incr("race", now=0)
    assert cache.get("m:race:0") == 1


# ------------------------------------------------------------------ campo cifrado
def test_encrypt_roundtrip_and_rotation(settings):
    fields._fernet.cache_clear()
    old = "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="
    new = "ZmVkY2JhOTg3NjU0MzIxMGZlZGNiYTk4NzY1NDMyMTA="
    settings.FIELD_ENCRYPTION_KEYS = [old]
    token = fields.encrypt("secreto")
    assert token != "secreto" and fields.decrypt(token) == "secreto"
    settings.FIELD_ENCRYPTION_KEYS = [new, old]  # rotación: la nueva cifra, ambas descifran
    assert fields.decrypt(token) == "secreto"
    settings.FIELD_ENCRYPTION_KEYS = [new]
    with pytest.raises(ImproperlyConfigured, match="no coincide"):
        fields.decrypt(token)
    settings.FIELD_ENCRYPTION_KEYS = ["no-es-fernet"]
    with pytest.raises(ImproperlyConfigured, match="inválida"):
        fields.encrypt("x")
    fields._fernet.cache_clear()


def test_encrypt_derives_local_key_when_absent(settings):
    settings.FIELD_ENCRYPTION_KEYS = []
    assert fields.decrypt(fields.encrypt("abc")) == "abc"


def test_encrypted_field_prep_and_from_db():
    field = fields.EncryptedCharField()
    assert field.max_length == 255
    assert field.get_prep_value("") == "" and field.from_db_value(None, None, None) is None
    stored = field.get_prep_value("valor")
    assert field.from_db_value(stored, None, None) == "valor"


# ------------------------------------------------------------------ máscara de logs
@given(
    st.text(alphabet="abcdefghijklmnopqrstuvwxyz234567", min_size=8, max_size=8),
    st.text(alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_", min_size=20, max_size=50),
)
def test_redact_never_leaks_integration_secret(prefix, secret):
    out = redact(f"token=wst_{prefix}_{secret} y Authorization: Bearer wst_{prefix}_{secret}")
    assert secret not in out


def test_redact_masks_signatures():
    assert "deadbeefcafe" not in redact("X-WS-Signature: sha256=deadbeefcafe0011")
