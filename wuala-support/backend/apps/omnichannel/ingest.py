"""
Ingesta de los webhooks de Meta (BR-IN-01..06). Sin I/O externo (AGATE-16): solo BD y caché.

Orden fijo: tipo soportado → capacidad → tamaño → JSON → canales por id de entrada →
firma con el app secret del canal → bandeja (`ChannelInbound`, efecto una vez) → 200.
El procesamiento se encola tras el commit (`schedule`), fuera de la medición de latencia.
"""

from __future__ import annotations

import hmac
import json
import logging

from django.conf import settings
from django.core.cache import cache
from django.db import transaction

from config.api_errors import ApiError

from . import adapters
from .adapters.base import verify_meta_signature
from .models import Channel, ChannelInbound

log = logging.getLogger(__name__)
security = logging.getLogger("security")

PENDING_KEY = "channels:pending"
SHEDDING_KEY = "channels:shedding"
PENDING_TTL_S = 2
RECOVERY_RATIO = 0.8
PENDING_STATUSES = (ChannelInbound.Status.ACCEPTED, ChannelInbound.Status.PROCESSING)


def _cfg(key: str):
    return settings.CHANNELS_PLATFORM[key]


def adapter_for(kind: str):
    adapter = adapters.get(kind)
    if adapter is None:
        raise ApiError("unsupported_channel", f"Tipo de canal no soportado: {kind}", http_status=404)
    return adapter


# ------------------------------------------------------------ BR-IN-01 verificación
def verify_challenge(kind: str, params) -> str:
    """Devuelve `hub.challenge` si `hub.verify_token` coincide con el de algún canal activo."""
    adapter_for(kind)
    token = params.get("hub.verify_token") or ""
    challenge = params.get("hub.challenge") or ""
    if params.get("hub.mode") != "subscribe" or not token or not challenge:
        raise ApiError("forbidden", "Verificación rechazada.", http_status=403)
    ok = False
    for channel in Channel.objects.filter(kind=kind, is_active=True).only("verify_token_env"):
        expected = channel.secret("verify_token_env")
        # Se comparan todos (sin cortar) para no filtrar por tiempo cuál coincidió.
        ok |= bool(expected) and hmac.compare_digest(expected.encode(), token.encode())
    if not ok:
        security.warning("Verificación de webhook de %s rechazada", kind, extra={"event": "channel_verify_denied"})
        raise ApiError("forbidden", "Verificación rechazada.", http_status=403)
    return challenge[:200]


# ------------------------------------------------------------ BR-IN-03 capacidad
def pending_count() -> int:
    count = cache.get(PENDING_KEY)
    if count is None:
        count = ChannelInbound.objects.filter(status__in=PENDING_STATUSES).count()
        cache.set(PENDING_KEY, count, timeout=PENDING_TTL_S)
    return count


def check_capacity() -> None:
    """503 + Retry-After por encima del umbral; la alerta se resuelve bajo el 80 % (histéresis)."""
    from apps.alerts import services as alerts

    limit = int(_cfg("INBOUND_MAX_PENDING"))
    count = pending_count()
    if count > limit:
        if cache.add(SHEDDING_KEY, 1, timeout=None):
            alerts.raise_alert(
                "ingest.shedding",
                severity="critical",
                source="channels",
                message=f"Entrada de canales saturada: {count} eventos pendientes (umbral {limit}).",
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
        alerts.resolve_condition("ingest.shedding", "channels")


def read_body(request) -> bytes:
    max_bytes = int(_cfg("INBOUND_MAX_BYTES"))
    too_large = ApiError("payload_too_large", f"El cuerpo supera {max_bytes} bytes.", http_status=413)
    raw_length = str(request.META.get("CONTENT_LENGTH") or "0")
    declared = int(raw_length) if raw_length.isdigit() else 0
    if declared > max_bytes:
        raise too_large
    body = request.body
    if len(body) > max_bytes:
        raise too_large
    return body


def parse_json(body: bytes) -> dict:
    try:
        doc = json.loads(body or b"null")
    except (ValueError, UnicodeDecodeError):
        doc = None
    if not isinstance(doc, dict):
        raise ApiError("invalid_envelope", "El cuerpo debe ser un objeto JSON.", http_status=400)
    return doc


# ------------------------------------------------------------ BR-IN-02 firma
def verified_channels(kind: str, entry_ids: list[str], body: bytes, signature: str | None) -> dict[str, Channel]:
    """
    Canales activos de esos ids cuya firma verifica con su app secret. Ninguno conocido → {}
    (se ignora con 200, BR-IN-05). Conocidos pero ninguna firma válida → 401 + alerta.
    """
    from apps.alerts import services as alerts

    channels = list(Channel.objects.filter(kind=kind, external_id__in=entry_ids, is_active=True))
    if not channels:
        return {}
    ok = {c.external_id: c for c in channels if verify_meta_signature(c.secret("app_secret_env"), body, signature)}
    if ok:
        return ok
    security.warning("Firma de Meta inválida (%s, canales %s)", kind, [c.id for c in channels])
    for channel in channels:
        alerts.raise_alert(
            "channel.signature_invalid",
            severity="warning",
            source=f"channel:{channel.id}",
            message=f"Webhook de {channel.name} con firma inválida o ausente.",
            data={"channel_id": channel.id},
        )
    raise ApiError("bad_signature", "Firma X-Hub-Signature-256 inválida o ausente.", http_status=401)


# ------------------------------------------------------------ BR-IN-04/06 aceptación
def accept(kind: str, doc: dict, channels: dict[str, Channel]) -> list[int]:
    """Crea un `ChannelInbound` por evento (los repetidos se ignoran). Devuelve ids pendientes."""
    adapter = adapter_for(kind)
    rows = []
    for event in adapter.parse(doc):
        channel = channels.get(event.entry_id)
        if channel is None or not event.external_id:
            continue
        rows.append(
            ChannelInbound(
                channel=channel,
                external_id=event.external_id,
                kind=event.kind,
                thread_id=event.thread_id,
                payload=event.as_payload(),
            )
        )
    if not rows:
        return []
    with transaction.atomic():
        ChannelInbound.objects.bulk_create(rows, ignore_conflicts=True)
    keys = {(r.channel_id, r.external_id) for r in rows}
    pending = ChannelInbound.objects.filter(
        channel_id__in={k[0] for k in keys},
        external_id__in={k[1] for k in keys},
        status=ChannelInbound.Status.ACCEPTED,
    ).values_list("id", "channel_id", "external_id")
    return [pk for pk, channel_id, ext in pending if (channel_id, ext) in keys]


def schedule(inbound_ids: list[int]) -> None:
    """Encola tras el commit (o de inmediato en autocommit)."""
    if inbound_ids:
        transaction.on_commit(lambda: [enqueue(i) for i in inbound_ids])


def enqueue(inbound_id: int) -> bool:
    """Si el broker falla, el evento queda `accepted`: el barrido lo reencola (60 s)."""
    from apps.conversations.dispatch import safe_delay

    from .tasks import process_channel_inbound

    return bool(safe_delay(process_channel_inbound, inbound_id, queue="ingest"))
