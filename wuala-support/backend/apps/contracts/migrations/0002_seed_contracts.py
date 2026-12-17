"""Contratos iniciales (FD U1, Q1-Q3 = A): order.cancel v1 y order.change_slot v1. Aditiva e idempotente."""

from django.db import migrations

ORDER_ID = {"type": "string", "pattern": "^[A-Za-z0-9-]{3,40}$"}
LOOKUPS = [
    {"name": "order", "operation": "getOrder", "params": {"orderId": "{input.order_id}"}},
    {"name": "grilla", "operation": "getGrillaManagement", "params": {"orderId": "{input.order_id}"}},
]
NOT_FOUND = {"fact": "order", "op": "exists", "code": "order.not_found", "message": "El pedido no existe en Wuala."}
WUALER = {
    "fact": "grilla.managed_by_wualer",
    "op": "ne",
    "value": True,
    "code": "order.managed_by_wualer",
    "message": "El wualer ya gestionó este pedido en la grilla.",
}

CONTRACTS = [
    {
        "key": "order.cancel",
        "version": 1,
        "title": "Cancelar pedido",
        "description": "Valida que el pedido pueda cancelarse y, con aprobación de un agente, lo cancela en Wuala.",
        "input_schema": {
            "type": "object",
            "required": ["order_id"],
            "additionalProperties": False,
            "properties": {"order_id": ORDER_ID, "reason": {"type": "string", "maxLength": 300}},
        },
        "lookups": LOOKUPS,
        "preconditions": [
            NOT_FOUND,
            {
                "fact": "order.status",
                "op": "not_in",
                "value": ["delivered", "cancelled"],
                "code": "order.not_cancellable",
                "message": "El pedido ya fue entregado o cancelado.",
            },
            {
                "fact": "order.issue",
                "op": "ne",
                "value": "technical",
                "code": "order.technical_issue",
                "message": "El pedido tiene una incidencia técnica abierta.",
            },
            WUALER,
        ],
        "action_operation": "cancelOrder",
        "action_params": {"orderId": "{input.order_id}"},
        "action_body": {"reason": "{input.reason}"},
        "requires_approval": True,
        "customer_message": "Tu pedido fue cancelado ✅",
    },
    {
        "key": "order.change_slot",
        "version": 1,
        "title": "Cambiar franja de entrega",
        "description": "Valida y cambia la franja de un pedido en curso (sin aprobación).",
        "input_schema": {
            "type": "object",
            "required": ["order_id", "slot"],
            "additionalProperties": False,
            "properties": {"order_id": ORDER_ID, "slot": {"enum": ["morning", "afternoon", "evening"]}},
        },
        "lookups": LOOKUPS,
        "preconditions": [
            NOT_FOUND,
            {
                "fact": "order.status",
                "op": "eq",
                "value": "in_progress",
                "code": "order.not_in_progress",
                "message": "Solo se cambia la franja de pedidos en curso.",
            },
            {
                "fact": "order.slot",
                "op": "ne",
                "value": "{input.slot}",
                "code": "slot.unchanged",
                "message": "La franja pedida es la misma que la actual.",
            },
            WUALER,
        ],
        "action_operation": "changeOrderSlot",
        "action_params": {"orderId": "{input.order_id}"},
        "action_body": {"slot": "{input.slot}"},
        "requires_approval": False,
        "customer_message": "La franja de tu pedido fue actualizada ✅",
    },
]


def seed(apps, schema_editor):
    Contract = apps.get_model("contracts", "Contract")
    for spec in CONTRACTS:
        fields = {k: v for k, v in spec.items() if k not in ("key", "version")}
        Contract.objects.get_or_create(key=spec["key"], version=spec["version"], defaults=fields)


class Migration(migrations.Migration):
    dependencies = [("contracts", "0001_initial")]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
