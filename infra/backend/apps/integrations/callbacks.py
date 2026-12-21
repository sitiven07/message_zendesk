"""
Entrega de callbacks firmados (LC-08, BR-CB-01..04, INT-OUT-01/02).

Defensa SSRF (BR-CB-01):
  1. esquema https (http solo en local);
  2. se resuelve el host UNA vez y se rechaza si cualquier IP no es pública
     (IPv4-mapped se normaliza);
  3. se conecta a la IP validada (sin segunda resolución → sin DNS rebinding),
     con `Host` y SNI del nombre original, sin redirecciones, timeout explícito y
     respuesta acotada.
"""

from __future__ import annotations

import ipaddress
import json
import socket
import time
from collections.abc import Callable
from urllib.parse import urlsplit, urlunsplit

import httpx
from django.conf import settings

from . import signing
from .resilience import Bulkhead, TransientError, bulkhead_for

Resolver = Callable[[str, int], list[str]]


class UnsafeURL(Exception):
    """El destino no es aceptable (permanente: no se reintenta)."""


class CallbackRejected(Exception):
    """El destino respondió 4xx distinto de 429 (permanente)."""

    def __init__(self, status: int):
        super().__init__(f"El destino rechazó el callback: HTTP {status}")
        self.status = status


def _cfg(key: str):
    return settings.INTEGRATION_PLATFORM[key]


def system_resolver(host: str, port: int) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise TransientError(f"No se pudo resolver {host}") from exc
    return sorted({info[4][0] for info in infos})


def is_public_ip(raw: str) -> bool:
    ip = ipaddress.ip_address(raw.split("%", 1)[0])
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
        or not ip.is_global
    )


def assert_safe_url(url: str, *, resolver: Resolver | None = None) -> tuple[str, str, int]:
    """Valida `url` y devuelve (host, ip_validada, puerto)."""
    parts = urlsplit(url)
    allowed = ("https",) if _cfg("CALLBACK_REQUIRE_HTTPS") else ("http", "https")
    if parts.scheme not in allowed:
        raise UnsafeURL(f"Esquema no permitido: {parts.scheme or '(vacío)'}")
    host = parts.hostname
    if not host or parts.username or parts.password:
        raise UnsafeURL("URL sin host o con credenciales")
    port = parts.port or (443 if parts.scheme == "https" else 80)
    allow = set() if _cfg("CALLBACK_REQUIRE_HTTPS") else set(_cfg("CALLBACK_ALLOW_HOSTS") or [])
    ips = (resolver or system_resolver)(host, port)
    if not ips:
        raise UnsafeURL(f"{host} no resuelve")
    if host in allow:
        return host, ips[0], port
    for ip in ips:
        if not is_public_ip(ip):
            raise UnsafeURL(f"{host} resuelve a una IP no pública")
    return host, ips[0], port


def _pinned_url(url: str, ip: str, port: int) -> str:
    parts = urlsplit(url)
    literal = f"[{ip}]" if ":" in ip else ip
    return urlunsplit((parts.scheme, f"{literal}:{port}", parts.path or "/", parts.query, ""))


def callback_body(req) -> bytes:
    public = req.as_public()
    doc = {k: public[k] for k in ("request_id", "type", "status", "result", "error_code", "finished_at")}
    return json.dumps(doc, separators=(",", ":"), ensure_ascii=False).encode()


def post_signed(
    req,
    *,
    resolver: Resolver | None = None,
    client: httpx.Client | None = None,
    now: int | None = None,
) -> int:
    """Envía el callback. Devuelve el status 2xx; lanza TransientError, UnsafeURL o CallbackRejected."""
    host, ip, port = assert_safe_url(req.callback_url, resolver=resolver)
    body = callback_body(req)
    ts = int(time.time()) if now is None else now
    headers = {
        "Content-Type": "application/json",
        "Host": host if port in (80, 443) else f"{host}:{port}",
        "X-WS-Timestamp": str(ts),
        "X-WS-Signature": signing.sign(req.integration.signing_secret, ts, body),
        "X-WS-Request-Id": str(req.public_id),
        "User-Agent": "wuala-support-callbacks/1",
    }
    timeout = float(_cfg("CALLBACK_TIMEOUT_S"))
    max_bytes = int(_cfg("CALLBACK_MAX_RESPONSE_BYTES"))
    http = client or httpx.Client(timeout=httpx.Timeout(timeout), follow_redirects=False)
    per_integration = Bulkhead(
        f"callbacks:{req.integration_id}", int(_cfg("BULKHEAD")["callbacks_per_integration"]), ttl=60
    )
    try:
        with bulkhead_for("callbacks"), per_integration:
            try:
                with http.stream(
                    "POST",
                    _pinned_url(req.callback_url, ip, port),
                    content=body,
                    headers=headers,
                    timeout=timeout,
                    extensions={"sni_hostname": host},
                ) as resp:
                    read = 0
                    for chunk in resp.iter_bytes():
                        read += len(chunk)
                        if read >= max_bytes:
                            break  # respuesta acotada: el resto se descarta
                    status = resp.status_code
            except httpx.HTTPError as exc:
                raise TransientError(f"Callback: error de red ({type(exc).__name__})") from exc
    finally:
        if client is None:
            http.close()
    if 200 <= status < 300:
        return status
    if status == 429 or status >= 500:
        raise TransientError(f"Callback: HTTP {status}")
    raise CallbackRejected(status)
