"""
Cliente para el servicio de triage externo (RAG/IA de Cristian).

POST /api/v1/triage/inbound/  → {"reply": str, "escalated": bool}
POST /api/v1/triage/closed/   → notifica cierre al servicio

Configuración (en .env.local / .env):
  EXTERNAL_TRIAGE_URL=http://192.168.8.231:8005
  EXTERNAL_TRIAGE_TOKEN=<bearer token>
  EXTERNAL_TRIAGE_CHANNEL_ID=1   (default=1)
"""

from __future__ import annotations

import logging

import httpx
from django.conf import settings

log = logging.getLogger(__name__)

_CFG = None


def _cfg() -> dict:
    global _CFG
    if _CFG is None:
        _CFG = settings.EXTERNAL_TRIAGE
    return _CFG


def is_enabled() -> bool:
    cfg = _cfg()
    return bool(cfg.get("URL") and cfg.get("TOKEN"))


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {_cfg()['TOKEN']}",
        "Content-Type": "application/json",
    }


def inbound(message: str, conversation_id: int, sender_name: str = "") -> dict:
    """
    Envía un mensaje al servicio externo y devuelve {"reply": str, "escalated": bool}.
    Lanza httpx.HTTPError si el servicio no responde.
    """
    cfg = _cfg()
    payload: dict = {
        "message": message[:4096],
        "channel_id": int(cfg.get("CHANNEL_ID", 1)),
        "conversation_id": conversation_id,
    }
    if sender_name:
        payload["sender_name"] = sender_name[:255]
    timeout = float(cfg.get("TIMEOUT", 15))
    resp = httpx.post(
        f"{cfg['URL']}/api/v1/triage/inbound/",
        json=payload,
        headers=_headers(),
        timeout=timeout,
    )
    resp.raise_for_status()
    return resp.json()


def closed(conversation_id: int) -> None:
    """Notifica al servicio externo que la conversación fue cerrada/resuelta."""
    cfg = _cfg()
    if not is_enabled():
        return
    payload = {
        "channel_id": int(cfg.get("CHANNEL_ID", 1)),
        "conversation_id": conversation_id,
    }
    timeout = float(cfg.get("TIMEOUT", 15))
    try:
        resp = httpx.post(
            f"{cfg['URL']}/api/v1/triage/closed/",
            json=payload,
            headers=_headers(),
            timeout=timeout,
        )
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        log.warning("external_triage.closed falló para conv=%s: %s", conversation_id, exc)
