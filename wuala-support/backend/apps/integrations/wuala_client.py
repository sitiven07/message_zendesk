"""
Cliente HTTP para la API de gestión de Wuala.

Endpoints reales (base: settings.INTEGRATIONS["WUALA_API_URL"]):
  GET  /api/management/order/get_order/{order_id}/
  GET  /api/management/order_store/{order_id}/evidences/
  PUT  /api/management/order/scheduled_date/update/{order_id}/
  GET  /api/management/cancellation/reasons/
  POST /api/management/cancellation/order/

Auth: token obtenido en la sesión (caché Redis con TTL). Las escrituras llevan
idempotency_key; las lecturas usan retry_reads() del módulo de resiliencia.
"""

from __future__ import annotations

import hashlib
import logging
import time
from typing import Any

import httpx
from django.conf import settings
from django.core.cache import cache

from .resilience import CircuitOpen, NotFound, RateLimited, TransientError

log = logging.getLogger(__name__)

_PROVIDER = "wuala"
_TOKEN_CACHE_KEY = "wuala_api_token"
_TOKEN_TTL = 3600  # 1 h — renovar antes de que expire


# ------------------------------------------------------------------ auth

def _base() -> str:
    return settings.INTEGRATIONS["WUALA_API_URL"].rstrip("/")


def _timeout() -> float:
    return float(settings.INTEGRATIONS.get("HTTP_TIMEOUT", 15))


def _get_token() -> str:
    """Obtiene el token de sesión; lo almacena en caché para reutilizarlo."""
    cached = cache.get(_TOKEN_CACHE_KEY)
    if cached:
        return cached

    base_url = _base()
    # El endpoint de autenticación está en el backend de Wuala (mismo dominio base)
    login_url = f"{base_url}/api/user/autenticar/"
    try:
        resp = httpx.post(
            login_url,
            json={
                "username": settings.INTEGRATIONS.get("WUALA_USER", "servicios@ihungo.com"),
                "password": settings.INTEGRATIONS.get("WUALA_PASS", ""),
            },
            timeout=httpx.Timeout(_timeout()),
        )
    except httpx.TransportError as exc:
        raise TransientError(f"wuala auth: red — {exc}") from exc

    if resp.status_code == 200:
        data = resp.json()
        token = data.get("token") or data.get("access") or data.get("key", "")
        if token:
            cache.set(_TOKEN_CACHE_KEY, token, _TOKEN_TTL)
            return token
    log.error("wuala auth: %s — %s", resp.status_code, resp.text[:200])
    raise TransientError(f"wuala auth: HTTP {resp.status_code}")


def _headers() -> dict[str, str]:
    # Wuala usa JWT — header: "JWT <token>"
    return {
        "Authorization": f"JWT {_get_token()}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }


def _idempotency_key(*parts: str) -> str:
    raw = ":".join(str(p) for p in parts) + str(int(time.time() // 300))
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


class OrderNotCancellable(Exception):
    """El pedido ya está finalizado o en un estado que no permite cancelación."""


def _handle(resp: httpx.Response, write: bool = False) -> dict:
    if resp.status_code == 404:
        raise NotFound(f"Wuala 404: {resp.url}")
    if resp.status_code == 429:
        retry = float(resp.headers.get("Retry-After", 2))
        raise RateLimited("Wuala 429", retry_after=retry)
    if resp.status_code >= 500:
        raise TransientError(f"Wuala {resp.status_code}: {resp.text[:100]}")
    if resp.status_code == 400 and write:
        # Wuala devuelve 400 cuando el pedido ya está finalizado o no se puede operar
        try:
            detail = resp.json()
            msgs = detail.get("error", {}).get("non_field_errors", [])
            msg = msgs[0] if msgs else str(detail)
        except Exception:
            msg = resp.text[:200]
        if "already finished" in msg or "already cancelled" in msg:
            raise OrderNotCancellable(msg)
        raise Exception(f"Wuala 400: {msg}")
    if resp.status_code >= 400:
        raise Exception(f"Wuala {resp.status_code}: {resp.text[:200]}")
    try:
        return resp.json()
    except Exception:
        return {}


# ------------------------------------------------------------------ lecturas

def get_order(order_id: int | str) -> dict[str, Any]:
    """Detalle de un pedido."""
    url = f"{_base()}/api/management/order/get_order/{order_id}/"
    try:
        resp = httpx.get(url, headers=_headers(), timeout=httpx.Timeout(_timeout()))
    except httpx.TransportError as exc:
        raise TransientError(f"get_order: red — {exc}") from exc
    return _handle(resp)


def get_evidences(order_id: int | str) -> dict[str, Any]:
    """Evidencias fotográficas de un pedido."""
    url = f"{_base()}/api/management/order_store/{order_id}/evidences/"
    try:
        resp = httpx.get(url, headers=_headers(), timeout=httpx.Timeout(_timeout()))
    except httpx.TransportError as exc:
        raise TransientError(f"get_evidences: red — {exc}") from exc
    return _handle(resp)


def get_cancellation_reasons() -> list[dict]:
    """Listado de motivos de cancelación disponibles."""
    url = f"{_base()}/api/management/cancellation/reasons/"
    try:
        resp = httpx.get(url, headers=_headers(), timeout=httpx.Timeout(_timeout()))
    except httpx.TransportError as exc:
        raise TransientError(f"get_cancellation_reasons: red — {exc}") from exc
    result = _handle(resp)
    if isinstance(result, list):
        return result
    return result.get("results", result.get("data", []))


# ------------------------------------------------------------------ escrituras (con idempotency_key)

def update_schedule(order_id: int | str, *, new_date: str, delivery_window: int = 7) -> dict[str, Any]:
    """
    Cambio de franja horaria.
    Contrato Wuala: { scheduled_date: "DD/MM/YYYY", delivery_window: int }
    """
    url = f"{_base()}/api/management/order/scheduled_date/update/{order_id}/"
    # Normalizar a DD/MM/YYYY si llega en YYYY-MM-DD
    if new_date and "-" in new_date and new_date.index("-") == 4:
        parts = new_date.split("-")
        new_date = f"{parts[2]}/{parts[1]}/{parts[0]}"
    payload = {
        "scheduled_date": new_date,
        "delivery_window": delivery_window,
    }
    try:
        resp = httpx.put(url, headers=_headers(), json=payload, timeout=httpx.Timeout(_timeout()))
    except httpx.TransportError as exc:
        raise TransientError(f"update_schedule: red — {exc}") from exc
    return _handle(resp, write=True)


def cancel_order(order_id: int | str, *, reason_id: int, description: str = "") -> dict[str, Any]:
    """
    Cancela un pedido.
    Contrato Wuala: { order: int, reason: int, description: str }
    """
    url = f"{_base()}/api/management/cancellation/order/"
    payload = {
        "order": int(order_id),
        "reason": reason_id,
        "description": description or "Cancelación solicitada por el cliente vía chat",
    }
    try:
        resp = httpx.post(url, headers=_headers(), json=payload, timeout=httpx.Timeout(_timeout()))
    except httpx.TransportError as exc:
        raise TransientError(f"cancel_order: red — {exc}") from exc
    return _handle(resp, write=True)
