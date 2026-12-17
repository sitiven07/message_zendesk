"""
Esquemas de entrada y validación de definiciones (BR-CT-02, BR-CT-07, LC-10).

Los validadores compilados se cachean por el JSON canónico del esquema (`lru_cache`
de 128): validar una entrada es O(tamaño de la entrada), sin recompilar.
"""

from __future__ import annotations

import functools
import json
import re

from django.core.exceptions import ValidationError
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

from apps.integrations import schemas as rule_schemas
from apps.integrations.openapi import parse_spec
from apps.integrations.rules import PLACEHOLDER

KEY_RE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z0-9_]+)+$")
NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,39}$")
MAX_LOOKUPS = 10
MAX_PRECONDITIONS = 30


@functools.lru_cache(maxsize=128)
def _validator(canonical: str) -> Draft202012Validator:
    return Draft202012Validator(json.loads(canonical))


def validator_for(schema: dict) -> Draft202012Validator:
    return _validator(json.dumps(schema, sort_keys=True, separators=(",", ":")))


def input_violations(schema: dict, data) -> list[dict]:
    """Violaciones `input.<keyword>` ordenadas por ruta (deterministas para los tests y la UI)."""
    errors = sorted(validator_for(schema).iter_errors(data), key=lambda e: (list(e.absolute_path), e.validator))
    return [
        {
            "code": f"input.{err.validator}",
            "path": "/".join(str(p) for p in err.absolute_path) or "$",
            "message": err.message[:300],
        }
        for err in errors[:20]
    ]


def _placeholders(value) -> set[str]:
    if isinstance(value, dict):
        return set().union(*(_placeholders(v) for v in value.values())) if value else set()
    if isinstance(value, list):
        return set().union(*(_placeholders(v) for v in value)) if value else set()
    if isinstance(value, str):
        return set(PLACEHOLDER.findall(value))
    return set()


def validate_definition(contract, spec: dict) -> None:
    """BR-CT-07: rechaza la definición con un mensaje por problema (ValidationError con lista)."""
    problems: list[str] = []
    operations = parse_spec(spec)

    if not KEY_RE.match(contract.key or ""):
        problems.append("key: formato dominio.accion (minúsculas, con al menos un punto)")
    try:
        Draft202012Validator.check_schema(contract.input_schema or {})
        if (contract.input_schema or {}).get("type") != "object":
            problems.append("input_schema: el tipo raíz debe ser object")
    except SchemaError as exc:
        problems.append(f"input_schema: {exc.message}")

    lookups = contract.lookups or []
    names: set[str] = set()
    if not isinstance(lookups, list) or len(lookups) > MAX_LOOKUPS:
        problems.append(f"lookups: lista de máximo {MAX_LOOKUPS}")
        lookups = []
    for i, lk in enumerate(lookups, 1):
        if not isinstance(lk, dict) or not NAME_RE.match(str(lk.get("name", ""))):
            problems.append(f"lookup {i}: 'name' obligatorio (minúsculas)")
            continue
        op = operations.get(lk.get("operation", ""))
        if op is None:
            problems.append(f"lookup {lk['name']}: operación inexistente en el spec")
        elif op.method != "GET":
            problems.append(f"lookup {lk['name']}: solo operaciones GET")
        names.add(lk["name"])
    allowed_roots = {"input"} | names

    conditions = contract.preconditions or []
    if not isinstance(conditions, list) or not conditions or len(conditions) > MAX_PRECONDITIONS:
        problems.append(f"preconditions: entre 1 y {MAX_PRECONDITIONS}")
        conditions = []
    for i, cond in enumerate(conditions, 1):
        if not isinstance(cond, dict) or not cond.get("code") or not cond.get("message"):
            problems.append(f"precondición {i}: 'code' y 'message' son obligatorios")
            continue
        try:
            rule_schemas.validate_conditions([{k: v for k, v in cond.items() if k not in ("code", "message")}])
        except ValidationError as exc:
            problems.append(f"precondición {i}: {' '.join(exc.messages).replace('Condición 1: ', '')}")
        if str(cond.get("fact", "")).split(".")[0] not in allowed_roots:
            problems.append(f"precondición {i}: 'fact' debe partir de input o de un lookup declarado")

    if contract.action_operation:
        op = operations.get(contract.action_operation)
        if op is None:
            problems.append("action_operation: operación inexistente en el spec")
        elif op.method == "GET":
            problems.append("action_operation: no puede ser GET")

    templates = [lk.get("params", {}) for lk in lookups if isinstance(lk, dict)]
    templates += [contract.action_params, contract.action_body] + [
        c.get("value") for c in conditions if isinstance(c, dict)
    ]
    for ref in sorted(_placeholders(templates)):
        if ref.split(".")[0] not in allowed_roots:
            problems.append(f"plantilla {{{ref}}}: solo input.* o hechos declarados")

    if problems:
        raise ValidationError(problems)
