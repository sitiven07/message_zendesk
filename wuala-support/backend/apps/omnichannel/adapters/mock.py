"""
Graph API simulada (solo DJANGO_ENV=local o pruebas: CHANNELS_MOCK_TRANSPORT).

Reglas según el destinatario (`to` en WhatsApp, `recipient.id` en Messenger):
    contiene "ERR"   → 503 (Meta caído: transitorio)
    contiene "BAD"   → 400 código 131026 (destinatario inválido)
    contiene "AUTH"  → 401 código 190 (token inválido: permanente)
    contiene "OLD"   → 400 código 131047 (fuera de la ventana de 24 h)
    otro             → 200 con un id de mensaje

Los envíos quedan en `SENT` (lista acotada) para que pruebas y smoke los inspeccionen.
"""

from __future__ import annotations

import itertools
import json
from collections import deque

import httpx

SENT: deque = deque(maxlen=500)
_ids = itertools.count(1)


def _recipient(body: dict) -> str:
    return str(body.get("to") or (body.get("recipient") or {}).get("id") or "")


def _error(status: int, code: int, message: str) -> httpx.Response:
    return httpx.Response(status, json={"error": {"code": code, "message": message}})


def _handler(request: httpx.Request) -> httpx.Response:
    try:
        body = json.loads(request.content or b"{}")
    except ValueError:
        return _error(400, 100, "JSON inválido")
    to = _recipient(body)
    if "ERR" in to:
        return _error(503, 2, "Servicio no disponible")
    if "BAD" in to:
        return _error(400, 131026, "Mensaje no entregable")
    if "AUTH" in to:
        return _error(401, 190, "Token inválido")
    if "OLD" in to:
        return _error(400, 131047, "Fuera de la ventana de re-engagement")
    n = next(_ids)
    SENT.append({"path": request.url.path, "body": body})
    if body.get("messaging_product") == "whatsapp":
        return httpx.Response(200, json={"messages": [{"id": f"wamid.MOCK{n}"}]})
    return httpx.Response(200, json={"recipient_id": to, "message_id": f"m_MOCK{n}"})


def transport() -> httpx.MockTransport:
    return httpx.MockTransport(_handler)
