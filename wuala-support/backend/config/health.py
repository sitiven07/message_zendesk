"""
Liveness y readiness (RF-08, DJ-SEC-07: sin shell).

  /health/            → liveness (el proceso responde)
  /api/health/ready/  → readiness: BD, caché y capa de canales
"""

import asyncio
import logging
import uuid

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.core.cache import cache
from django.db import connection
from django.http import JsonResponse

log = logging.getLogger(__name__)
CHECK_TIMEOUT = 2.0


def health(_request):
    return JsonResponse({"status": "ok"})


def _check_db():
    connection.ensure_connection()
    with connection.cursor() as cur:
        cur.execute("SELECT 1")


def _check_cache():
    key = f"ready:{uuid.uuid4().hex}"
    cache.set(key, "1", 5)
    if cache.get(key) != "1":
        raise RuntimeError("cache no devuelve el valor escrito")
    cache.delete(key)


def _check_channels():
    layer = get_channel_layer()
    if layer is None:
        raise RuntimeError("sin capa de canales")

    async def probe():
        await asyncio.wait_for(layer.group_send("health.probe", {"type": "noop"}), CHECK_TIMEOUT)

    async_to_sync(probe)()


CHECKS = {"db": _check_db, "cache": _check_cache, "channels": _check_channels}


def ready(_request):
    results = {}
    for name, fn in CHECKS.items():
        try:
            fn()
            results[name] = "ok"
        except Exception:  # noqa: BLE001 - cada dependencia se reporta, sin trazas al cliente
            log.exception("readiness: falla %s", name)
            results[name] = "fail"
    ok = all(v == "ok" for v in results.values())
    return JsonResponse({"status": "ready" if ok else "unavailable", "checks": results}, status=200 if ok else 503)
