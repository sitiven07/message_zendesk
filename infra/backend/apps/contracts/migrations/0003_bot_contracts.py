"""
Contratos del bot de triaje N1 (order.bot_cancel, order.bot_change_date).

- order.bot_cancel    : el cliente ya confirmó → requires_approval=False, ejecuta directo.
- order.bot_change_date: cambio de fecha con DD/MM/YYYY + delivery_window → sin aprobación.

Estos contratos NO usan el motor OpenAPI (action_operation=''); la ejecución real
la hace contracts.services.bot_execute() con wuala_client. El contrato aporta
validación declarativa, idempotencia y auditoría.
"""

from django.db import migrations

BOT_CONTRACTS = [
    {
        "key": "order.bot_cancel",
        "version": 1,
        "title": "Cancelar pedido (bot)",
        "description": (
            "El cliente confirmó la cancelación en el chat. "
            "El bot ejecuta directamente sin aprobación adicional del agente."
        ),
        "input_schema": {
            "type": "object",
            "required": ["order_id"],
            "additionalProperties": False,
            "properties": {
                "order_id": {"type": "string", "minLength": 1, "maxLength": 20},
                "reason_id": {"type": "integer"},
                "description": {"type": "string", "maxLength": 300},
            },
        },
        "lookups": [],
        "preconditions": [
            {
                "fact": "input.order_id",
                "op": "exists",
                "code": "order_id.required",
                "message": "El número de pedido es obligatorio.",
            }
        ],
        "action_operation": "",
        "action_params": {},
        "action_body": {},
        "requires_approval": False,
        "enabled": False,
        "customer_message": "✅ Tu pedido ha sido cancelado exitosamente. Si necesitas algo más, estamos aquí.",
    },
    {
        "key": "order.bot_change_date",
        "version": 1,
        "title": "Cambiar fecha de entrega (bot)",
        "description": (
            "El cliente confirmó la nueva fecha en el chat. "
            "El bot ejecuta directamente el cambio de franja horaria en Wuala."
        ),
        "input_schema": {
            "type": "object",
            "required": ["order_id", "new_date"],
            "additionalProperties": False,
            "properties": {
                "order_id": {"type": "string", "minLength": 1, "maxLength": 20},
                "new_date": {"type": "string", "description": "DD/MM/YYYY o YYYY-MM-DD"},
                "delivery_window": {"type": "integer", "minimum": 1, "maximum": 30},
            },
        },
        "lookups": [],
        "preconditions": [
            {
                "fact": "input.order_id",
                "op": "exists",
                "code": "order_id.required",
                "message": "El número de pedido es obligatorio.",
            }
        ],
        "action_operation": "",
        "action_params": {},
        "action_body": {},
        "requires_approval": False,
        "enabled": False,
        "customer_message": "✅ La fecha de entrega de tu pedido fue actualizada exitosamente.",
    },
]


def seed(apps, schema_editor):
    Contract = apps.get_model("contracts", "Contract")
    for spec in BOT_CONTRACTS:
        fields = {k: v for k, v in spec.items() if k not in ("key", "version")}
        Contract.objects.get_or_create(key=spec["key"], version=spec["version"], defaults=fields)


class Migration(migrations.Migration):
    dependencies = [("contracts", "0002_seed_contracts")]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
