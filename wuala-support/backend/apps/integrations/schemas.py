"""
Validación estructural de la configuración editable (BR-26..BR-28):
`CorrectionRule.conditions/params/body` y `Topic.facts`.

Se usa desde `Model.clean()` (admin) y desde los serializers REST, para que una
regla mal formada se rechace al guardarla y no al atender a un cliente.
"""

from __future__ import annotations

from django.core.exceptions import ValidationError

VALID_OPS = {"eq", "ne", "in", "not_in", "exists", "missing", "gt", "gte", "lt", "lte", "contains"}
OPS_WITHOUT_VALUE = {"exists", "missing"}
MAX_ITEMS = 50


def validate_conditions(value) -> None:
    if not isinstance(value, list):
        raise ValidationError("Las condiciones deben ser una lista.")
    if len(value) > MAX_ITEMS:
        raise ValidationError(f"Máximo {MAX_ITEMS} condiciones.")
    for i, cond in enumerate(value, 1):
        if not isinstance(cond, dict):
            raise ValidationError(f"Condición {i}: debe ser un objeto.")
        unknown = set(cond) - {"fact", "op", "value"}
        if unknown:
            raise ValidationError(f"Condición {i}: claves no permitidas {sorted(unknown)}.")
        fact = cond.get("fact")
        if not isinstance(fact, str) or not fact.strip():
            raise ValidationError(f"Condición {i}: 'fact' es obligatorio (texto).")
        op = cond.get("op", "eq")
        if op not in VALID_OPS:
            raise ValidationError(f"Condición {i}: operador '{op}' inválido. Use: {', '.join(sorted(VALID_OPS))}.")
        if op not in OPS_WITHOUT_VALUE and "value" not in cond:
            raise ValidationError(f"Condición {i}: el operador '{op}' requiere 'value'.")
        if op in {"in", "not_in"} and not isinstance(cond.get("value"), list | str):
            raise ValidationError(f"Condición {i}: '{op}' requiere una lista (o un placeholder).")


def validate_object(value, label: str) -> None:
    if not isinstance(value, dict):
        raise ValidationError(f"'{label}' debe ser un objeto JSON.")


def validate_facts(value) -> None:
    if not isinstance(value, list):
        raise ValidationError("Los datos a consultar deben ser una lista.")
    if len(value) > MAX_ITEMS:
        raise ValidationError(f"Máximo {MAX_ITEMS} consultas.")
    for i, spec in enumerate(value, 1):
        if not isinstance(spec, dict):
            raise ValidationError(f"Consulta {i}: debe ser un objeto.")
        for key in ("name", "operation"):
            if not isinstance(spec.get(key), str) or not spec[key].strip():
                raise ValidationError(f"Consulta {i}: '{key}' es obligatorio (texto).")
        if "params" in spec and not isinstance(spec["params"], dict):
            raise ValidationError(f"Consulta {i}: 'params' debe ser un objeto.")
