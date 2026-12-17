"""
Autenticación y autorización de integraciones (LC-01..LC-03, P-SEG-01).

- IntegrationTokenAuthentication: `Authorization: Bearer wst_...`. Si la cabecera no
  es un token de integración devuelve None (otra autenticación, p. ej. JWT de agente,
  puede intentarlo). Un token `wst_` inválido → 401 `invalid_token` sin revelar motivo.
- HasScope: exige el scope de la vista a los tokens; los agentes JWT pasan solo si la
  vista lo permite (`allow_agents = True`).
- check_rate(): límite por token, ventana fija, sin esperar (429 + Retry-After).
"""

from __future__ import annotations

import logging
import math
import re
import time

from django.conf import settings
from drf_spectacular.extensions import OpenApiAuthenticationExtension
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.permissions import BasePermission

from apps.accounts.permissions import is_agent
from config.api_errors import ApiError

from . import tokens
from .models import Integration, IntegrationToken
from .resilience import RateLimited, RateLimiter

security = logging.getLogger("security")

WWW_AUTHENTICATE = 'Bearer error="invalid_token"'
IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9._:-]{1,120}$")


class IntegrationPrincipal:
    """`request.user` cuando autentica un token de integración (no es un usuario Django)."""

    is_authenticated = True
    is_anonymous = False
    is_staff = False
    is_superuser = False
    agent = None

    def __init__(self, integration: Integration):
        self.integration = integration
        self.pk = None

    def __str__(self):
        return f"integración:{self.integration.name}"


def bearer(request) -> str | None:
    header = get_authorization_header(request).decode("latin-1")
    scheme, _, value = header.partition(" ")
    if scheme.lower() != "bearer" or not value.strip():
        return None
    return value.strip()


class IntegrationTokenAuthentication(BaseAuthentication):
    def authenticate(self, request):
        raw = bearer(request)
        if raw is None or not raw.startswith(tokens.TOKEN_PREFIX):
            return None
        try:
            record = tokens.verify_token(raw)
        except tokens.InvalidToken as exc:
            security.warning(
                "token de integración rechazado",
                extra={"event": "integration_token_rejected", "token": tokens.mask(raw), "reason": exc.reason},
            )
            raise ApiError(
                "invalid_token",
                "Token inválido, vencido o revocado.",
                http_status=401,
                headers={"WWW-Authenticate": WWW_AUTHENTICATE},
            ) from exc
        return IntegrationPrincipal(record.integration), record

    def authenticate_header(self, request):
        return WWW_AUTHENTICATE


def integration_token(request) -> IntegrationToken | None:
    return request.auth if isinstance(request.auth, IntegrationToken) else None


def require_scope(request, scope: str) -> None:
    token = integration_token(request)
    if token is not None and scope not in token.scopes:
        raise ApiError("insufficient_scope", f"El token no tiene el scope «{scope}».", http_status=403)


class HasScope(BasePermission):
    """La vista declara `required_scope`; `allow_agents` admite también JWT de agente."""

    def has_permission(self, request, view):
        token = integration_token(request)
        if token is not None:
            require_scope(request, view.required_scope)
            return True
        return bool(getattr(view, "allow_agents", False) and is_agent(request.user))


def idempotency_key(headers) -> str:
    """BR-WH-07 / BR-EX-02: `Idempotency-Key` obligatoria, 1 a 120 caracteres [A-Za-z0-9._:-]."""
    key = (headers.get("Idempotency-Key") or "").strip()
    if not IDEMPOTENCY_RE.match(key):
        raise ApiError(
            "idempotency_key_required",
            "Cabecera Idempotency-Key obligatoria: 1 a 120 caracteres [A-Za-z0-9._:-].",
            http_status=400,
        )
    return key


def check_rate(token: IntegrationToken, *, clock=None) -> None:
    """BR-TK-07: N pedidos por ventana y por token; sin espera (la ingesta debe ser rápida)."""
    limiter = RateLimiter(
        f"ingest:{token.prefix}", settings.INTEGRATION_PLATFORM["INGEST_RATE"], max_wait=0, clock=clock
    )
    try:
        limiter.acquire()
    except RateLimited as exc:
        now = (clock or time.time)()
        retry_after = max(1, math.ceil(limiter.window - (now % limiter.window)))
        raise ApiError(
            "rate_limited",
            "Límite de pedidos por token alcanzado.",
            http_status=429,
            headers={"Retry-After": str(retry_after)},
        ) from exc


class IntegrationTokenScheme(OpenApiAuthenticationExtension):
    """Documenta el token de integración en OpenAPI (esquema `integrationToken`)."""

    target_class = IntegrationTokenAuthentication
    name = "integrationToken"

    def get_security_definition(self, auto_schema):
        return {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "wst_<prefijo8>_<secreto>",
            "description": "Token de integración emitido por un supervisor (scopes por token).",
        }
