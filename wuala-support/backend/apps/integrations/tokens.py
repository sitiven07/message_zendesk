"""
Tokens Bearer de integración (FR-01, BR-TK-01..08, NFR-S15).

Formato `wst_<prefijo8>_<secreto>`:
  - prefijo: 8 caracteres base32 en minúscula, único e indexado → búsqueda O(1);
  - secreto: `secrets.token_urlsafe(32)` (256 bits). Solo se guarda su SHA-256
    (con esa entropía no hace falta un KDF lento) y se compara en tiempo constante.
El texto completo existe una sola vez: en el `IssuedToken` devuelto al emitir/rotar.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import Integration, IntegrationToken

audit = logging.getLogger("audit")
security = logging.getLogger("security")

PREFIX_ALPHABET = "abcdefghijklmnopqrstuvwxyz234567"
PREFIX_LEN = 8
TOKEN_PREFIX = "wst_"
LAST_USED_RESOLUTION_S = 60


class TokenError(Exception):
    """Error de gestión de tokens con código del catálogo (400)."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class InvalidToken(Exception):
    """Token rechazado. `reason` solo va al log: al cliente siempre se le dice lo mismo (BR-TK-06)."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True, slots=True)
class IssuedToken:
    token: str  # texto plano: solo vive en esta respuesta
    record: IntegrationToken


def _platform() -> dict:
    return settings.INTEGRATION_PLATFORM


def hash_secret(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def parse(raw: str) -> tuple[str, str] | None:
    """`wst_<prefijo>_<secreto>` → (prefijo, secreto); None si el formato no es válido."""
    if not raw or not raw.startswith(TOKEN_PREFIX):
        return None
    rest = raw[len(TOKEN_PREFIX) :]
    prefix, sep, secret = rest.partition("_")
    if not sep or len(prefix) != PREFIX_LEN or not secret or any(c not in PREFIX_ALPHABET for c in prefix):
        return None
    return prefix, secret


def mask(raw: str) -> str:
    parsed = parse(raw)
    return f"{TOKEN_PREFIX}{parsed[0]}***" if parsed else "***"


def validate_scopes(scopes: Iterable[str]) -> list[str]:
    clean = sorted(set(scopes or []))
    unknown = [s for s in clean if s not in IntegrationToken.SCOPES]
    if not clean or unknown:
        raise TokenError(
            "invalid_scopes", f"Scopes inválidos {unknown or '[]'}; use: {', '.join(IntegrationToken.SCOPES)}"
        )
    return clean


def _expiry(expires_at: datetime | None, now: datetime) -> datetime:
    max_days = int(_platform()["TOKEN_MAX_DAYS"])
    if expires_at is None:
        return now + timedelta(days=int(_platform()["TOKEN_DEFAULT_DAYS"]))
    if expires_at <= now or expires_at > now + timedelta(days=max_days):
        raise TokenError("invalid_expiry", f"El vencimiento debe estar entre ahora y {max_days} días.")
    return expires_at


def _new_raw() -> tuple[str, str, str]:
    prefix = "".join(secrets.choice(PREFIX_ALPHABET) for _ in range(PREFIX_LEN))
    secret = secrets.token_urlsafe(32)
    return f"{TOKEN_PREFIX}{prefix}_{secret}", prefix, secret


def issue_token(
    integration: Integration,
    *,
    scopes: Iterable[str],
    expires_at: datetime | None = None,
    by=None,
    now: datetime | None = None,
) -> IssuedToken:
    now = now or timezone.now()
    clean = validate_scopes(scopes)
    expiry = _expiry(expires_at, now)
    for _ in range(3):  # colisión de prefijo: probabilidad ~1e-12, se reintenta
        raw, prefix, secret = _new_raw()
        try:
            with transaction.atomic():
                record = IntegrationToken.objects.create(
                    integration=integration,
                    prefix=prefix,
                    secret_hash=hash_secret(secret),
                    scopes=clean,
                    expires_at=expiry,
                    created_by=by,
                )
        except IntegrityError:
            continue
        audit.info(
            "token emitido",
            extra={"integration_id": integration.id, "token": record.masked, "agent_id": getattr(by, "id", None)},
        )
        return IssuedToken(token=raw, record=record)
    raise TokenError("token_collision", "No se pudo generar un token único; reintente.")  # pragma: no cover


def verify_token(raw: str, *, now: datetime | None = None) -> IntegrationToken:
    """Devuelve el token activo o lanza `InvalidToken` (motivo solo para el log)."""
    now = now or timezone.now()
    parsed = parse(raw)
    if parsed is None:
        raise InvalidToken("malformed")
    prefix, secret = parsed
    record = IntegrationToken.objects.select_related("integration").filter(prefix=prefix).first()
    if record is None:
        raise InvalidToken("unknown_prefix")
    if not hmac.compare_digest(record.secret_hash, hash_secret(secret)):
        raise InvalidToken("bad_secret")
    if record.revoked_at is not None:
        raise InvalidToken("revoked")
    if now >= record.expires_at:
        raise InvalidToken("expired")
    if record.grace_until is not None and now >= record.grace_until:
        raise InvalidToken("grace_over")
    if not record.integration.is_active:
        raise InvalidToken("integration_inactive")
    if record.last_used_at is None or (now - record.last_used_at).total_seconds() >= LAST_USED_RESOLUTION_S:
        IntegrationToken.objects.filter(pk=record.pk).update(last_used_at=now)  # ≤ 1 escritura/minuto
        record.last_used_at = now
    return record


def revoke_token(token: IntegrationToken, *, by=None, now: datetime | None = None) -> IntegrationToken:
    if token.revoked_at is None:
        token.revoked_at = now or timezone.now()
        token.save(update_fields=["revoked_at"])
        audit.info(
            "token revocado",
            extra={"integration_id": token.integration_id, "token": token.masked, "agent_id": getattr(by, "id", None)},
        )
    return token


@transaction.atomic
def rotate_token(token: IntegrationToken, *, by=None, now: datetime | None = None) -> IssuedToken:
    """Nuevo token con los mismos scopes y la misma vigencia; el anterior vale 24 h más (BR-TK-05)."""
    now = now or timezone.now()
    token = IntegrationToken.objects.select_for_update().get(pk=token.pk)
    if not token.is_active(now):
        raise TokenError("token_inactive", "Solo se rota un token activo.")
    lifetime = token.expires_at - token.created_at
    max_life = timedelta(days=int(_platform()["TOKEN_MAX_DAYS"]))
    issued = issue_token(
        token.integration, scopes=token.scopes, expires_at=now + min(lifetime, max_life), by=by, now=now
    )
    token.grace_until = now + timedelta(hours=int(_platform()["TOKEN_GRACE_HOURS"]))
    token.save(update_fields=["grace_until"])
    audit.info(
        "token rotado",
        extra={"integration_id": token.integration_id, "old": token.masked, "new": issued.record.masked},
    )
    return issued
