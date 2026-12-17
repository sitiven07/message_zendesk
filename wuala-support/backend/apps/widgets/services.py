"""
Fachada de widgets (FR-08, BR-WG-01..07, AGATE-15).

- create / save_draft / publish / rollback: ciclo borrador → versión publicada → historial.
- lookup(key): lo publicado de un widget activo, cacheado (anti-estampida) e invalidado al
  publicar. Lo usan la configuración pública, la página del iframe y la sesión.
- origin_allowed / frame_ancestors: BR-WG-02/05/06.
"""

from __future__ import annotations

import logging

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.omnichannel import services as channels
from config.api_errors import ApiError
from config.cache import cached, invalidate

from . import schema
from .models import WidgetConfig, WidgetVersion

audit = logging.getLogger("audit")

CONFIG_TTL_S = 60
MISSING = "missing"


def _key(public_key: str) -> str:
    return f"widget:cfg:{public_key}"


def _invalidate(public_key: str) -> None:
    """Ya y tras el commit: así ningún lector recachea el valor viejo durante la transacción."""
    invalidate(_key(public_key))
    transaction.on_commit(lambda: invalidate(_key(public_key)))


def _validated(draft) -> dict:
    config, errors = schema.validate_config(draft, local=settings.IS_LOCAL)
    if errors:
        raise ApiError("invalid_config", "La configuración no es válida.", http_status=422, details=errors)
    return config


# ------------------------------------------------------------------ gestión
@transaction.atomic
def create(name: str, *, user=None, draft=None) -> WidgetConfig:
    config = _validated(draft if draft is not None else {})
    channel = channels.create_web_channel(f"Widget · {name}", user=user)
    widget = WidgetConfig.objects.create(name=name, channel=channel, draft=config, created_by=user)
    audit.info("widget creado", extra={"widget_id": widget.id, "user_id": getattr(user, "id", None)})
    return widget


@transaction.atomic
def update(widget: WidgetConfig, *, user=None, name=None, draft=None, is_active=None) -> WidgetConfig:
    fields = ["updated_at"]
    if draft is not None:
        widget.draft = _validated(draft)
        fields.append("draft")
    if name is not None and name != widget.name:
        widget.name = name
        fields.append("name")
        channels.rename_web_channel(widget.channel, f"Widget · {name}")
    if is_active is not None and is_active != widget.is_active:
        widget.is_active = is_active
        fields.append("is_active")
        channels.set_active(widget.channel, is_active)
    widget.save(update_fields=fields)
    _invalidate(widget.public_key)
    audit.info("widget editado", extra={"widget_id": widget.id, "user_id": getattr(user, "id", None)})
    return widget


@transaction.atomic
def publish(widget: WidgetConfig, *, user=None) -> WidgetConfig:
    widget = WidgetConfig.objects.select_for_update().get(pk=widget.pk)
    config = _validated(widget.draft)
    if not config["allowed_origins"]:
        raise ApiError("origins_required", "Agregue al menos un origen permitido antes de publicar.", http_status=422)
    widget.published = config
    widget.version += 1
    widget.published_at = timezone.now()
    widget.published_by = user
    widget.save(update_fields=["published", "version", "published_at", "published_by", "updated_at"])
    WidgetVersion.objects.create(widget=widget, version=widget.version, config=config, published_by=user)
    _invalidate(widget.public_key)
    audit.info(
        "widget publicado",
        extra={"widget_id": widget.id, "version": widget.version, "user_id": getattr(user, "id", None)},
    )
    return widget


@transaction.atomic
def rollback(widget: WidgetConfig, version: int, *, user=None) -> WidgetConfig:
    """Vuelve a una versión anterior publicándola como versión NUEVA (el historial no se reescribe)."""
    old = WidgetVersion.objects.filter(widget=widget, version=version).first()
    if old is None:
        raise ApiError("not_found", f"La versión {version} no existe.", http_status=404)
    widget.draft = old.config
    widget.save(update_fields=["draft", "updated_at"])
    return publish(widget, user=user)


# ------------------------------------------------------------------ lectura pública
def lookup(public_key: str) -> dict | None:
    """{key, version, channel_id, origins, public} de un widget activo y publicado, o None."""
    if not public_key.startswith("wk_") or len(public_key) > 20:
        return None

    def compute():
        widget = (
            WidgetConfig.objects.filter(public_key=public_key, is_active=True)
            .only("public_key", "version", "published", "channel_id")
            .first()
        )
        if widget is None or not widget.is_published:
            return MISSING
        return {
            "key": widget.public_key,
            "version": widget.version,
            "channel_id": widget.channel_id,
            "origins": widget.allowed_origins,
            "public": schema.public_view(widget.published),
        }

    entry = cached(_key(public_key), CONFIG_TTL_S, compute)
    return None if entry == MISSING else entry


def public_config(entry: dict) -> dict:
    return {"key": entry["key"], "version": entry["version"], **entry["public"]}


def origin_allowed(entry: dict, origin: str) -> bool:
    return schema.origin_matches(origin, entry["origins"])


def frame_ancestors(entry: dict | None, *, preview: bool = False) -> str:
    sources = list(entry["origins"]) if entry else []
    if entry and preview and settings.CONSOLE_ORIGIN:
        sources.append(settings.CONSOLE_ORIGIN)
    return "frame-ancestors " + (" ".join(sources) if sources else "'none'")


def widget_origin_ok(origin: str) -> bool:
    """El `Origin` de la sesión con clave debe ser el del propio widget (ajuste 2 del plan)."""
    if not origin:
        return False
    norm = schema.normalize_origin(origin, allow_http=True, allow_wildcard=False)
    candidates = [settings.WIDGET_PUBLIC_URL] + (list(settings.CORS_ALLOWED_ORIGINS) if settings.IS_LOCAL else [])
    return norm is not None and norm in {
        schema.normalize_origin(c, allow_http=True, allow_wildcard=False) for c in candidates if c
    }


def snippet(widget: WidgetConfig) -> str:
    base = settings.WIDGET_PUBLIC_URL or "https://soporte.example.com"
    return f'<script src="{base}/embed.js" data-widget="{widget.public_key}" async></script>'
