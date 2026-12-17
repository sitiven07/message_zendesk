"""
Registro de handlers por `type` del webhook (LC-06, BR-PR, tabla de handlers).

Cada handler:
  - declara su scope extra (además de `hooks:write`) y un validador ligero de `data`
    que la ingesta ejecuta antes de aceptar (422 temprano, sin I/O);
  - recibe el `InboundRequest` y devuelve el `result` (dict);
  - lanza `PermanentError(code)` para fallar sin reintento; cualquier
    `TransientError` se reintenta con full jitter (BR-PR-02).

Otras apps (contratos) registran sus tipos en `AppConfig.ready()` (inversión de
dependencias: la ingesta no conoce a los contratos).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from django.db import transaction

Validator = Callable[[dict], list[str]]
Handler = Callable[..., "dict | Pending"]


class PermanentError(Exception):
    """Falla sin reintento con un código del catálogo (BR-PR-03)."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code
        self.message = message or code


@dataclass(frozen=True, slots=True)
class Pending:
    """Resultado parcial: el pedido espera una decisión humana (BR-EX-03) y no se cierra aún."""

    result: dict


@dataclass(frozen=True, slots=True)
class HandlerSpec:
    type: str
    fn: Handler
    validate: Validator
    scope: str | None = None


_REGISTRY: dict[str, HandlerSpec] = {}


def register(type_: str, *, validate: Validator, scope: str | None = None):
    def deco(fn: Handler) -> Handler:
        _REGISTRY[type_] = HandlerSpec(type_, fn, validate, scope)
        return fn

    return deco


def get(type_: str) -> HandlerSpec | None:
    return _REGISTRY.get(type_)


def types() -> list[str]:
    return sorted(_REGISTRY)


# ------------------------------------------------------------ hook: fin de una Correction
_CORRECTION_HOOKS: list[Callable] = []


def on_correction_finished(hook: Callable) -> None:
    """Otras apps (contratos) se enteran de que una corrección terminó (executed/failed/rejected)."""
    if hook not in _CORRECTION_HOOKS:
        _CORRECTION_HOOKS.append(hook)


def correction_finished(correction) -> None:
    """Se llama tras el commit; un hook que falla no rompe el flujo de corrección."""
    import logging

    for hook in list(_CORRECTION_HOOKS):
        try:
            hook(correction)
        except Exception:  # noqa: BLE001 - aislamiento entre módulos
            logging.getLogger(__name__).exception("hook de corrección %s falló", getattr(hook, "__name__", hook))


# ------------------------------------------------------------ validadores
def _str(data: dict, key: str, *, max_len: int, required: bool = True) -> list[str]:
    value = data.get(key)
    if value is None or value == "":
        return [f"data.{key}: obligatorio"] if required else []
    if not isinstance(value, str):
        return [f"data.{key}: debe ser texto"]
    if len(value) > max_len:
        return [f"data.{key}: máximo {max_len} caracteres"]
    return []


def _int(data: dict, key: str, *, lo: int, hi: int, required: bool = True) -> list[str]:
    value = data.get(key)
    if value is None:
        return [f"data.{key}: obligatorio"] if required else []
    if isinstance(value, bool) or not isinstance(value, int) or not lo <= value <= hi:
        return [f"data.{key}: entero entre {lo} y {hi}"]
    return []


def validate_conversation_open(data: dict) -> list[str]:
    customer = data.get("customer")
    if not isinstance(customer, dict):
        return ["data.customer: obligatorio (objeto)"]
    errors = [f"data.customer.{e[5:]}" for e in _str(customer, "name", max_len=120)]
    for key, max_len in (("email", 254), ("phone", 40), ("external_id", 120)):
        errors += [f"data.customer.{e[5:]}" for e in _str(customer, key, max_len=max_len, required=False)]
    errors += _str(data, "message", max_len=4000)
    errors += _int(data, "priority", lo=1, hi=5, required=False)
    return errors


def validate_note_create(data: dict) -> list[str]:
    return _int(data, "conversation_id", lo=1, hi=2**63 - 1) + _str(data, "body", max_len=2000)


def validate_alert_raise(data: dict) -> list[str]:
    from apps.alerts.models import Alert

    errors = _str(data, "kind", max_len=40) + _str(data, "message", max_len=300)
    if data.get("severity") not in Alert.Severity.values:
        errors.append(f"data.severity: una de {', '.join(Alert.Severity.values)}")
    if "data" in data and not isinstance(data["data"], dict):
        errors.append("data.data: debe ser objeto")
    return errors


# ------------------------------------------------------------ handlers base
@register("conversation.open", validate=validate_conversation_open)
def conversation_open(req) -> dict:
    """BR-CO-01: caso nuevo directo a la cola humana, sin bot."""
    conv = open_integration_case(
        req,
        customer=req.payload["data"]["customer"],
        message=req.payload["data"]["message"],
        priority=req.payload["data"].get("priority") or 3,
    )
    return {"conversation_id": conv.id}


def open_integration_case(req, *, customer: dict, message: str, priority: int = 3, reason: str | None = None):
    """Abre y escala un caso de origen integración. Idempotente por pedido (reintentos)."""
    from apps.conversations import services
    from apps.conversations.models import Conversation

    if req.conversation_id:
        return Conversation.objects.get(pk=req.conversation_id)
    name = req.integration.name
    with transaction.atomic():
        conv = services.open_conversation(
            name=customer["name"],
            email=customer.get("email") or "",
            phone=customer.get("phone") or "",
            external_id=customer.get("external_id") or "",
            context={"source": f"integration:{req.integration_id}", "request_id": str(req.public_id)},
            start_bot=False,
        )
        conv = services.get_conversation(conv.id, lock=True)
        services.escalate(conv, reason=reason or f"Abierto desde {name}", priority=priority)
        services.log_event(conv, "integration.opened", integration=name, request_id=str(req.public_id))
        req.conversation_id = conv.id
        type(req).objects.filter(pk=req.pk).update(conversation_id=conv.id)
    services.post_customer_message(conv.id, body=message, client_msg_id=f"wh:{req.public_id}")
    return conv


@register("note.create", validate=validate_note_create)
def note_create(req) -> dict:
    """BR-NT-01: nota interna; sobre una conversación cerrada también se permite."""
    from apps.conversations import services

    data = req.payload["data"]
    try:
        conv = services.get_conversation(data["conversation_id"])
    except services.ServiceError as exc:
        raise PermanentError("conversation_not_found", "La conversación no existe.") from exc
    msg = services.post_internal_note(conv, f"[{req.integration.name}] {data['body']}")
    return {"message_id": msg.id}


@register("alert.raise", validate=validate_alert_raise)
def alert_raise(req) -> dict:
    from apps.alerts import services as alerts

    data = req.payload["data"]
    alert = alerts.raise_alert(
        f"external.{data['kind']}"[:40],
        severity=data["severity"],
        source=f"integration:{req.integration_id}",
        message=data["message"],
        data=data.get("data") or {},
    )
    return {"alert_id": alert.id, "count": alert.count}
