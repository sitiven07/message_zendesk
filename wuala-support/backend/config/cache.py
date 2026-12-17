"""
Caché anti-estampida (FR-11, NFR-R4, P-REN-02).

`cached()` implementa cache-aside con:
  - un solo recalculador por clave (lock con `cache.add`, atómico),
  - entrega del valor anterior ("stale") mientras otro proceso recalcula,
  - espera acotada (≤ 200 ms) si aún no existe ningún valor, y degradación a
    calcular localmente si nadie terminó a tiempo.

Así, N lectores concurrentes de una clave vencida provocan 1 cálculo, no N.
"""

from __future__ import annotations

import hashlib
import time
from collections.abc import Callable

from django.core.cache import cache as default_cache

WAIT_STEP_S = 0.02
WAIT_STEPS = 10


def cached[T](
    key: str,
    ttl: int,
    compute: Callable[[], T],
    *,
    stale_ttl: int = 30,
    lock_ttl: int = 10,
    cache=None,
    sleep: Callable[[float], None] | None = None,
    clock: Callable[[], float] | None = None,
) -> T:
    store = cache or default_cache
    now = (clock or time.time)()
    entry = store.get(key)
    if entry is not None and entry["exp"] > now:
        return entry["v"]
    lock_key = f"{key}:lock"
    if store.add(lock_key, 1, lock_ttl):
        try:
            value = compute()
            store.set(key, {"v": value, "exp": now + ttl}, ttl + stale_ttl)
            return value
        finally:
            store.delete(lock_key)
    if entry is not None:
        return entry["v"]  # valor anterior mientras otro proceso recalcula
    pause = sleep or time.sleep
    for _ in range(WAIT_STEPS):
        pause(WAIT_STEP_S)
        entry = store.get(key)
        if entry is not None:
            return entry["v"]
    return compute()  # nadie terminó a tiempo: se calcula aquí (degradación controlada)


def invalidate(*keys: str, cache=None) -> None:
    (cache or default_cache).delete_many(list(keys))


def etag_for(payload: bytes | str) -> str:
    """ETag fuerte (entre comillas, RFC 9110) de 16 hex del SHA-256 del cuerpo."""
    data = payload.encode() if isinstance(payload, str) else payload
    return f'"{hashlib.sha256(data).hexdigest()[:16]}"'
