"""
Ingesta del webhook (LC-05, BR-WH-04..11). Sin I/O externo (AGATE-16): solo BD y caché.

La vista (api_v1) aplica el orden fijo de BR-WH: auth → scope → rate → capacidad →
tamaño → firma → Idempotency-Key → sobre → idempotencia → aceptación.
Este módulo aporta cada paso como función pura o casi pura, para probarlos aislados.
"""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

from django.conf import settings
from django.core.cache import cache
from django.db import IntegrityError, transaction

from config.api_errors import ApiError

from . import handlers, signing
from .models import InboundRequest, Integration

log = logging.getLogger(__name__)

IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9._:-]{1,120}$")
PENDING_KEY = "ingest:pending"
SHEDDING_KEY = "ingest:shedding"
PENDING_TTL_S = 2
RECOVERY_RATIO = 0.8
PENDING_STATUSES = (InboundRequest.Status.ACCEPTED, InboundRequest.Status.PROCESSING)


@dataclass(frozen=True, slots=True)
class Envelope:
    type: str
    data: dict
    callback_url: str


def _cfg(key: str):
    return settings.INTEGRATION_PLATFORM[key]


# ------------------------------------------------------------ BR-WH-04 capacidad
def pending_count() -> int:
    """Pendientes reales (sin los que esperan aprobación humana), cacheado 2 s."""
    count = cache.get(PENDING_KEY)
    if count is None:
        count = InboundRequest.objects.filter(status__in=PENDING_STATUSES, awaiting_approval=False).count()
        cache.set(PENDING_KEY, count, timeout=PENDING_TTL_S)
    return count


def check_capacity() -> None:
    """503 por encima del umbral; la alerta se resuelve por debajo del 80 % (histéresis)."""
    from apps.alerts import services as alerts

    limit = int(_cfg("INGEST_MAX_PENDING"))
    count = pending_count()
    if count > limit:
        if cache.add(SHEDDING_KEY, 1, timeout=None):  # solo el primero de la racha alerta
            alerts.raise_alert(
                "ingest.shedding",
                severity="critical",
                source="ingest",
                message=f"Ingesta saturada: {count} pedidos pendientes (umbral {limit}).",
                data={"pending": count, "limit": limit},
                auto_resolvable=True,
            )
        raise ApiError(
            "overloaded",
            "El servicio está saturado; reintente más tarde.",
            http_status=503,
            headers={"Retry-After": "30"},
        )
    if count < limit * RECOVERY_RATIO and cache.get(SHEDDING_KEY):
        cache.delete(SHEDDING_KEY)
        alerts.resolve_condition("ingest.shedding", "ingest")


# ------------------------------------------------------------ BR-WH-05 tamaño
def read_body(request) -> bytes:
    max_bytes = int(_cfg("INGEST_MAX_BYTES"))
    too_large = ApiError("payload_too_large", f"El cuerpo supera {max_bytes} bytes.", http_status=413)
    try:
        declared = int(request.META.get("CONTENT_LENGTH") or 0)
    except ValueError:
        declared = 0
    if declared > max_bytes:
        raise too_large
    body = request.body
    if len(body) > max_bytes:
        raise too_large
    return body


# ------------------------------------------------------------ BR-WH-06 firma
def check_signature(integration: Integration, headers, body: bytes, *, now: int | None = None) -> None:
    signature = headers.get("X-WS-Signature")
    if not integration.require_signature and not signature:
        return
    now = int(time.time()) if now is None else now
    try:
        signing.verify(integration.signing_secret, headers.get("X-WS-Timestamp"), body, signature, now=now)
    except signing.SignatureError as exc:
        raise ApiError(exc.code, exc.message, http_status=401) from exc
    if not signing.claim_nonce(integration.id, signature):
        raise ApiError("replayed", "Esta firma ya fue usada.", http_status=401)


# ------------------------------------------------------------ BR-WH-07 clave
def idempotency_key(headers) -> str:
    key = (headers.get("Idempotency-Key") or "").strip()
    if not IDEMPOTENCY_RE.match(key):
        raise ApiError(
            "idempotency_key_required",
            "Cabecera Idempotency-Key obligatoria: 1 a 120 caracteres [A-Za-z0-9._:-].",
            http_status=400,
        )
    return key


# ------------------------------------------------------------ BR-WH-08 sobre
def valid_callback_url(url: str) -> str | None:
    """Validación sintáctica al aceptar; la de SSRF completa ocurre al entregar (callbacks.py)."""
    if not isinstance(url, str) or len(url) > 500:
        return "callback_url: texto de máximo 500 caracteres"
    parts = urlsplit(url)
    allowed = ("https",) if _cfg("CALLBACK_REQUIRE_HTTPS") else ("http", "https")
    if parts.scheme not in allowed or not parts.hostname:
        return f"callback_url: URL absoluta con esquema {' o '.join(allowed)}"
    if parts.username or parts.password:
        return "callback_url: sin credenciales en la URL"
    return None


def parse_envelope(body: bytes) -> Envelope:
    try:
        doc = json.loads(body or b"null")
    except (ValueError, UnicodeDecodeError):
        doc = None
    if not isinstance(doc, dict):
        raise ApiError("invalid_envelope", "El cuerpo debe ser un objeto JSON.", http_status=422)
    errors: list[str] = []
    type_ = doc.get("type")
    spec = handlers.get(type_) if isinstance(type_, str) else None
    if spec is None:
        errors.append(f"type: uno de {', '.join(handlers.types())}")
    data = doc.get("data")
    if not isinstance(data, dict):
        errors.append("data: debe ser objeto")
    elif spec is not None:
        errors += spec.validate(data)
    callback_url = doc.get("callback_url") or ""
    if callback_url and (problem := valid_callback_url(callback_url)):
        errors.append(problem)
    if errors:
        raise ApiError("invalid_envelope", "El sobre no es válido.", http_status=422, details={"errors": errors})
    return Envelope(type=type_, data=data, callback_url=callback_url)


def check_type_scope(token, envelope: Envelope) -> None:
    """BR-WH-02 (parte por tipo): se evalúa al conocer el `type`."""
    spec = handlers.get(envelope.type)
    if token is not None and spec and spec.scope and spec.scope not in token.scopes:
        raise ApiError("insufficient_scope", f"El token no tiene el scope «{spec.scope}».", http_status=403)


# ------------------------------------------------------------ BR-WH-09/10 aceptación
def _existing(integration: Integration, key: str, type_: str) -> InboundRequest | None:
    found = InboundRequest.objects.filter(integration=integration, idempotency_key=key).first()
    if found is not None and found.type != type_:
        raise ApiError("idempotency_conflict", "La Idempotency-Key ya se usó con otro type.", http_status=409)
    return found


def accept(
    integration: Integration, *, key: str, envelope: Envelope, token_prefix: str = ""
) -> tuple[InboundRequest, bool]:
    """Devuelve (pedido, creado). Un duplicado (o una carrera) devuelve el original."""
    if (found := _existing(integration, key, envelope.type)) is not None:
        return found, False
    try:
        with transaction.atomic():
            req = InboundRequest.objects.create(
                integration=integration,
                token_prefix=token_prefix,
                idempotency_key=key,
                type=envelope.type,
                payload={"data": envelope.data},
                callback_url=envelope.callback_url,
            )
            transaction.on_commit(lambda: enqueue(req.id))
    except IntegrityError:  # dos entregas simultáneas de la misma clave
        return _existing(integration, key, envelope.type), False
    return req, True


def enqueue(request_id: int) -> bool:
    """Si el broker falla, el pedido queda `accepted`: dispatch alerta y el barrido lo reencola."""
    from apps.conversations.dispatch import safe_delay

    from .tasks import process_inbound

    return bool(safe_delay(process_inbound, request_id, queue="ingest"))
