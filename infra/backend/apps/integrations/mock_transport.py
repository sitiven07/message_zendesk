"""
API Wuala simulada (para desarrollo y pruebas), servida como transporte httpx.

Reglas según el número de pedido:
    empieza por "X"     → 404 (no existe)
    contiene "ERR"      → 503 (API caída → el caso se escala)
    contiene "T"        → issue = "technical"
    contiene "D"        → status = "delivered" (ya entregado)
    último dígito par   → la grilla indica gestión del wualer
    último dígito 0-4   → fechas desactualizadas
"""

import json
import re

import httpx

ROUTE = re.compile(r"^/v1/(?P<res>orders|grilla/orders)/(?P<id>[^/]+)(?:/(?P<action>[\w-]+))?$")


def _order(order_id: str) -> dict:
    last = order_id[-1]
    digit = int(last) if last.isdigit() else 5
    return {
        "id": order_id,
        "status": "delivered" if "D" in order_id else "in_progress",
        "slot": "morning",
        "issue": "technical" if "T" in order_id else None,
        "dates_outdated": digit <= 4,
        "wualer_id": "WR-" + order_id[-3:],
    }


def _handler(request: httpx.Request) -> httpx.Response:
    m = ROUTE.match(request.url.path)
    if not m:
        return httpx.Response(404, json={"detail": "ruta no existe"})
    order_id, res, action = m["id"], m["res"], m["action"]
    if "ERR" in order_id:
        return httpx.Response(503, json={"detail": "servicio no disponible"})
    if order_id.startswith("X"):
        return httpx.Response(404, json={"detail": "pedido no existe"})
    body = json.loads(request.content or b"{}")
    if res == "grilla/orders":
        last = order_id[-1]
        managed = last.isdigit() and int(last) % 2 == 0
        return httpx.Response(200, json={"managed_by_wualer": managed, "note": "Gestión registrada" if managed else ""})
    if request.method == "GET" and action is None:
        return httpx.Response(200, json=_order(order_id))
    if request.method == "POST" and action == "cancel":
        return httpx.Response(200, json={"id": order_id, "status": "cancelled"})
    if request.method == "POST" and action == "slot":
        if body.get("slot") not in {"morning", "afternoon", "evening"}:
            return httpx.Response(422, json={"detail": "franja inválida"})
        return httpx.Response(200, json={"id": order_id, "slot": body["slot"]})
    if request.method == "POST" and action == "refresh-dates":
        return httpx.Response(200, json={"id": order_id, "dates_outdated": False})
    if request.method == "POST" and action == "status":
        return httpx.Response(200, json={"id": order_id, "status": body.get("status")})
    return httpx.Response(405, json={"detail": "método no permitido"})


def mock_transport() -> httpx.MockTransport:
    return httpx.MockTransport(_handler)
