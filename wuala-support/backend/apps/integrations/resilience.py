"""
Resiliencia de llamadas salientes (INT-OUT-01..04, AIN-RES-02/04).

- RateLimiter:     ventana fija de 1 s compartida en caché (Redis en prod) por proveedor.
- CircuitBreaker:  closed → open (N fallos seguidos) → half_open (1 prueba tras enfriamiento).
- retry_reads():   reintenta SOLO operaciones idempotentes (lecturas) con backoff + jitter,
                   respetando `Retry-After`. Las escrituras nunca pasan por aquí.

El estado vive en la caché para que todas las réplicas del worker lo compartan.
"""

from __future__ import annotations

import logging
import random
import time
from collections.abc import Callable
from dataclasses import dataclass
from email.utils import parsedate_to_datetime

from django.conf import settings
from django.core.cache import cache

log = logging.getLogger(__name__)


class IntegrationError(Exception):
    """Falla de red/servidor o petición inválida (el caso se escala)."""


class NotFound(IntegrationError):
    """404: el recurso no existe (es un hecho válido, no una falla)."""


class TransientError(IntegrationError):
    """Falla transitoria (timeout, red, 429, 5xx): una lectura puede reintentarse."""

    def __init__(self, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after


class RateLimited(TransientError):
    """Se superó el límite saliente local hacia el proveedor."""


class CircuitOpen(IntegrationError):
    """El proveedor está marcado como caído: no se llama (se escala de inmediato)."""


# ------------------------------------------------------------------ utilidades
def parse_rate(rate: str) -> tuple[int, float]:
    """'10/s' → (10, 1.0). Unidades: s, m (min), h."""
    try:
        num, unit = rate.split("/")
        seconds = {"s": 1.0, "sec": 1.0, "m": 60.0, "min": 60.0, "h": 3600.0, "hour": 3600.0}[unit.strip().lower()]
        n = int(num)
        if n <= 0:
            raise ValueError
        return n, seconds
    except (ValueError, KeyError) as exc:
        raise ValueError(f"Rate inválido: {rate!r} (use p.ej. '10/s')") from exc


def parse_retry_after(value: str | None) -> float | None:
    """`Retry-After` en segundos o fecha HTTP → segundos (≥ 0)."""
    if not value:
        return None
    value = value.strip()
    if value.isdigit():
        return float(value)
    try:
        return max(0.0, parsedate_to_datetime(value).timestamp() - time.time())
    except (TypeError, ValueError, IndexError, OverflowError):
        return None


# ------------------------------------------------------------------ rate limit
class RateLimiter:
    def __init__(self, provider: str, rate: str, *, max_wait: float = 1.0, sleep=None, clock=None):
        self.provider = provider
        self.limit, self.window = parse_rate(rate)
        self.max_wait = max_wait
        self._sleep = sleep or (lambda s: time.sleep(s))
        self._clock = clock or (lambda: time.time())

    def _key(self, now: float) -> str:
        return f"rl:{self.provider}:{int(now // self.window)}"

    def _try(self) -> bool:
        key = self._key(self._clock())
        cache.add(key, 0, timeout=int(self.window) + 1)
        try:
            count = cache.incr(key)
        except ValueError:  # la clave expiró entre add e incr
            cache.set(key, 1, timeout=int(self.window) + 1)
            count = 1
        return count <= self.limit

    def acquire(self) -> None:
        if self._try():
            return
        now = self._clock()
        wait = self.window - (now % self.window)
        if wait <= self.max_wait:
            self._sleep(wait)
            if self._try():
                return
        raise RateLimited(f"{self.provider}: límite saliente {self.limit}/{self.window:g}s alcanzado")


# ------------------------------------------------------------------ circuit breaker
@dataclass
class CircuitState:
    state: str = "closed"  # closed | open | half_open
    failures: int = 0
    opened_at: float = 0.0


class CircuitBreaker:
    TTL = 600

    def __init__(self, provider: str, *, failures: int, cooldown: float, clock=None):
        self.provider = provider
        self.threshold = failures
        self.cooldown = cooldown
        self._clock = clock or (lambda: time.time())

    @property
    def key(self) -> str:
        return f"cb:{self.provider}"

    def _load(self) -> CircuitState:
        raw = cache.get(self.key)
        return CircuitState(**raw) if isinstance(raw, dict) else CircuitState()

    def _save(self, st: CircuitState) -> None:
        cache.set(self.key, vars(st), self.TTL)

    @property
    def state(self) -> str:
        return self._load().state

    def before_call(self) -> None:
        st = self._load()
        if st.state == "closed":
            return
        if st.state == "open":
            if self._clock() - st.opened_at < self.cooldown:
                raise CircuitOpen(f"{self.provider}: proveedor no disponible (circuito abierto)")
            st.state = "half_open"
            self._save(st)
        # En half_open solo una prueba a la vez: las demás esperan a que se resuelva.
        if not cache.add(f"{self.key}:probe", 1, timeout=max(1, int(self.cooldown))):
            raise CircuitOpen(f"{self.provider}: proveedor en prueba (circuito semiabierto)")

    def on_success(self) -> None:
        st = self._load()
        if st.state != "closed" or st.failures:
            self._save(CircuitState())
            cache.delete(f"{self.key}:probe")

    def on_failure(self) -> None:
        st = self._load()
        st.failures += 1
        if st.state == "half_open" or st.failures >= self.threshold:
            if st.state != "open":
                log.error("Circuito ABIERTO para %s tras %s fallos", self.provider, st.failures)
            st.state = "open"
            st.opened_at = self._clock()
        self._save(st)
        cache.delete(f"{self.key}:probe")


# ------------------------------------------------------------------ reintentos
def backoff_delay(attempt: int, *, base: float, cap: float, retry_after: float | None = None) -> float:
    """Backoff exponencial con jitter completo; `Retry-After` manda si viene (acotado a `cap`)."""
    if retry_after is not None:
        return min(cap, max(0.0, retry_after))
    return min(cap, random.uniform(0, base * (2**attempt)))  # noqa: S311 - jitter, no criptografía


def retry_reads[T](fn: Callable[[], T], *, retries: int, base: float, cap: float, sleep=None) -> T:
    """Ejecuta `fn` reintentando solo `TransientError` (máx `retries` reintentos)."""
    attempt = 0
    while True:
        try:
            return fn()
        except TransientError as exc:
            if attempt >= retries:
                raise
            delay = backoff_delay(attempt, base=base, cap=cap, retry_after=exc.retry_after)
            log.warning("Reintento %s/%s en %.2fs: %s", attempt + 1, retries, delay, exc)
            (sleep or time.sleep)(delay)
            attempt += 1


def for_provider(provider: str) -> tuple[RateLimiter, CircuitBreaker]:
    cfg = settings.INTEGRATIONS
    return (
        RateLimiter(provider, cfg["WUALA_API_RATE"]),
        CircuitBreaker(provider, failures=cfg["CB_FAILURES"], cooldown=cfg["CB_COOLDOWN_SECONDS"]),
    )
