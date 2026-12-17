"""
Firma HMAC de webhooks entrantes y callbacks salientes (INT-WHK-01, BR-WH-06, NFR-S17).

    X-WS-Timestamp: <segundos unix>
    X-WS-Signature: sha256=<hex( HMAC-SHA256(secreto, f"{ts}.".encode() + cuerpo) )>

Anti-replay: ventana de ±300 s más un nonce (la propia firma) guardado en caché
con `cache.add` (atómico, O(1)) durante 600 s.
"""

from __future__ import annotations

import hashlib
import hmac

from django.conf import settings
from django.core.cache import cache

SCHEME = "sha256="


class SignatureError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _key(secret: str | bytes) -> bytes:
    return secret.encode() if isinstance(secret, str) else secret


def sign(secret: str | bytes, timestamp: int, body: bytes) -> str:
    mac = hmac.new(_key(secret), f"{timestamp}.".encode() + body, hashlib.sha256)
    return SCHEME + mac.hexdigest()


def verify(
    secret: str | bytes,
    timestamp: str | None,
    body: bytes,
    signature: str | None,
    *,
    now: int,
    window: int | None = None,
) -> int:
    """Valida ventana temporal y firma (tiempo constante). Devuelve el timestamp."""
    window = int(settings.INTEGRATION_PLATFORM["SIGNATURE_WINDOW_S"]) if window is None else window
    if not signature or not signature.startswith(SCHEME):
        raise SignatureError("bad_signature", "Falta la firma X-WS-Signature (sha256=...).")
    try:
        ts = int(timestamp or "")
    except ValueError as exc:
        raise SignatureError("stale_timestamp", "X-WS-Timestamp ausente o inválido.") from exc
    if abs(now - ts) > window:
        raise SignatureError("stale_timestamp", f"X-WS-Timestamp fuera de la ventana de {window} s.")
    expected = sign(secret, ts, body)
    if not hmac.compare_digest(expected, signature.strip()):
        raise SignatureError("bad_signature", "La firma no coincide con el cuerpo.")
    return ts


def claim_nonce(integration_id: int, signature: str, *, ttl: int | None = None) -> bool:
    """True si la firma no se había visto (la reserva); False si es una repetición."""
    ttl = int(settings.INTEGRATION_PLATFORM["NONCE_TTL_S"]) if ttl is None else ttl
    digest = hashlib.sha256(signature.encode()).hexdigest()[:32]
    return cache.add(f"nonce:{integration_id}:{digest}", 1, timeout=ttl)
