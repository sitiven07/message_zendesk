"""
Cliente HTTP de la Graph API de Meta (INT-OUT-01/02/03, BR-OUT-08/10).

Orden fijo de protecciones de U1: breaker → rate → bulkhead → HTTP con `timeout=` explícito.
El reintento con full jitter vive en la tarea (`deliver_message` → `run_resilient`).
"""

from __future__ import annotations

import httpx
from django.conf import settings

from apps.integrations.resilience import CircuitOpen, TransientError, for_provider, guarded_call

from .base import SendError

PROVIDER = "meta"
# Códigos de error de Meta (cuerpo `{"error": {"code": …}}`) que no son culpa del canal.
RECIPIENT_CODES = {131026, 131030, 131051, 551, 2018108, 2018278}
WINDOW_CODES = {131047, 10}  # fuera de la ventana de respuesta / política de mensajería
AUTH_CODES = {190, 200, 10_000}


def _cfg(key: str):
    return settings.CHANNELS_PLATFORM[key]


def _timeout() -> httpx.Timeout:
    return httpx.Timeout(_cfg("META_READ_TIMEOUT_S"), connect=_cfg("META_CONNECT_TIMEOUT_S"))


def _transport():
    if _cfg("MOCK_TRANSPORT"):
        from . import mock

        return mock.transport()
    return None


def classify(status: int, body: dict) -> SendError:
    """Clasifica una respuesta de error (función pura)."""
    err = body.get("error") if isinstance(body, dict) else None
    code = int(err.get("code", 0) or 0) if isinstance(err, dict) else 0
    message = str(err.get("message", ""))[:200] if isinstance(err, dict) else ""
    if status == 429 or status >= 500:
        return SendError("transient", f"http_{status}", message)
    if code in WINDOW_CODES:
        return SendError("window", f"meta_{code}", message)
    if code in RECIPIENT_CODES:
        return SendError("recipient", f"meta_{code}", message)
    if status in (401, 403) or code in AUTH_CODES:
        return SendError("permanent", "auth_failed", message or f"HTTP {status}")
    return SendError("permanent", f"meta_{code or status}", message or f"HTTP {status}")


def post(channel, path: str, body: dict, *, client: httpx.Client | None = None) -> dict:
    """
    POST a la Graph API. Devuelve el JSON de éxito o lanza:
      - TransientError / CircuitOpen (la tarea reintenta),
      - SendError(permanent | recipient | window) (no se reintenta).
    """
    token = channel.secret("token_env")
    if not token:
        raise SendError("permanent", "missing_credentials", f"Falta la variable {channel.token_env or '(sin nombre)'}")
    limiter, breaker, bulkhead = for_provider(PROVIDER)
    url = f"{_cfg('META_GRAPH_BASE').rstrip('/')}/{path.lstrip('/')}"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    http = client or httpx.Client(timeout=_timeout(), transport=_transport(), follow_redirects=False)

    def request() -> httpx.Response:
        try:
            return http.post(url, json=body, headers=headers, timeout=_timeout())
        except httpx.HTTPError as exc:
            breaker.on_failure()
            raise TransientError(f"meta: {type(exc).__name__}") from exc

    try:
        resp = guarded_call(breaker, limiter, bulkhead, request)
    finally:
        if client is None:
            http.close()
    try:
        data = resp.json() if resp.content else {}
    except ValueError:
        data = {}
    if resp.status_code == 429 or resp.status_code >= 500:
        breaker.on_failure()
        raise TransientError(f"meta: HTTP {resp.status_code}")
    breaker.on_success()  # un 4xx es respuesta válida del proveedor: no es caída
    if resp.status_code >= 400:
        raise classify(resp.status_code, data)
    return data if isinstance(data, dict) else {}


__all__ = ["CircuitOpen", "SendError", "TransientError", "classify", "post"]
