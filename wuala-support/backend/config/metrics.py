"""
Métricas operativas en caché con memoria acotada (NFR-O2, P-REN-03).

- Contadores por minuto: clave `m:<nombre>:<minuto_epoch>` con TTL de 61 min.
- Latencia: histograma de buckets fijos por minuto → p50/p95 en O(buckets).
- Sin tareas de limpieza: el TTL acota la memoria (≈ 60 claves por métrica).

Son métricas *operativas* (última hora), no históricas: se pierden al reiniciar
la caché. Lo histórico vive en el esquema estrella (U4).
"""

from __future__ import annotations

import time
from collections.abc import Iterable

from django.core.cache import cache as default_cache

TTL_S = 3660
WINDOW_MIN = 60
# Límite superior (ms) de cada bucket; el último representa "> 250 ms".
BUCKETS_MS: tuple[int, ...] = (5, 10, 20, 50, 100, 250, 1000)


def _minute(now: float | None) -> int:
    return int((now if now is not None else time.time()) // 60)


def incr(name: str, n: int = 1, *, now: float | None = None, cache=None) -> None:
    store = cache or default_cache
    key = f"m:{name}:{_minute(now)}"
    try:
        store.incr(key, n)
    except ValueError:
        # La clave no existe todavía: add es atómico; si otro proceso la creó, incr.
        if not store.add(key, n, TTL_S):
            store.incr(key, n)


def bucket_for(ms: float) -> int:
    for bound in BUCKETS_MS:
        if ms <= bound:
            return bound
    return BUCKETS_MS[-1]


def observe_latency(name: str, ms: float, *, now: float | None = None, cache=None) -> None:
    incr(f"lat:{name}:{bucket_for(ms)}", now=now, cache=cache)


def _sum(name: str, minutes: Iterable[int], store) -> int:
    keys = [f"m:{name}:{m}" for m in minutes]
    return sum(int(v) for v in store.get_many(keys).values())


def percentile(counts: dict[int, int], p: float) -> int | None:
    total = sum(counts.values())
    if total == 0:
        return None
    target = p * total
    seen = 0
    for bound in BUCKETS_MS:
        seen += counts.get(bound, 0)
        if seen >= target:
            return bound
    return BUCKETS_MS[-1]  # pragma: no cover - inalcanzable: seen == total al final


def snapshot(counters: Iterable[str], latencies: Iterable[str] = (), *, now: float | None = None, cache=None) -> dict:
    """Totales de la última hora y percentiles de latencia (en ms, cota superior del bucket)."""
    store = cache or default_cache
    end = _minute(now)
    minutes = range(end - WINDOW_MIN + 1, end + 1)
    result: dict = {"window_minutes": WINDOW_MIN, "counters": {}, "latency_ms": {}}
    for name in counters:
        result["counters"][name] = _sum(name, minutes, store)
    for name in latencies:
        counts = {b: _sum(f"lat:{name}:{b}", minutes, store) for b in BUCKETS_MS}
        result["latency_ms"][name] = {
            "count": sum(counts.values()),
            "p50": percentile(counts, 0.50),
            "p95": percentile(counts, 0.95),
        }
    return result
