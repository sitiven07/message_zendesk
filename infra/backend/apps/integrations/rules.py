"""
Validación del caso contra las reglas de la base de conocimiento.

    1. gather_facts(): consulta en Wuala (OpenAPI) los datos que el tema declara
       en `Topic.facts` (p.ej. pedido y grilla).
    2. evaluate():    recorre las CorrectionRule del tema por prioridad y
       devuelve la primera cuyas condiciones se cumplan.
    3. render():      arma los parámetros/cuerpo de la corrección con los datos.

Todo es puro (sin BD salvo leer reglas) para poder probarlo fácilmente.
"""

from __future__ import annotations

import re
from typing import Any

from apps.knowledge.models import CorrectionRule, Topic

from .openapi import NotFound, OpenAPIClient

PLACEHOLDER = re.compile(r"\{([\w.]+)\}")
_MISSING = object()


def lookup(facts: dict, path: str, default=_MISSING):
    cur: Any = facts
    for part in path.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return default
    return cur


def render(value, facts: dict):
    """Sustituye {placeholders}. Si el string es solo un placeholder conserva el tipo."""
    if isinstance(value, dict):
        return {k: render(v, facts) for k, v in value.items()}
    if isinstance(value, list):
        return [render(v, facts) for v in value]
    if not isinstance(value, str):
        return value
    whole = PLACEHOLDER.fullmatch(value)
    if whole:
        found = lookup(facts, whole[1])
        return None if found is _MISSING else found

    def repl(m):
        found = lookup(facts, m[1])
        return "" if found is _MISSING or found is None else str(found)

    return PLACEHOLDER.sub(repl, value)


OPS = {
    "eq": lambda a, b: a == b,
    "ne": lambda a, b: a != b,
    "in": lambda a, b: a in (b or []),
    "not_in": lambda a, b: a not in (b or []),
    "gt": lambda a, b: a is not None and a > b,
    "gte": lambda a, b: a is not None and a >= b,
    "lt": lambda a, b: a is not None and a < b,
    "lte": lambda a, b: a is not None and a <= b,
    "contains": lambda a, b: a is not None and b in a,
}


def condition_ok(cond: dict, facts: dict) -> bool:
    value = lookup(facts, cond["fact"], None)
    op = cond.get("op", "eq")
    if op == "exists":
        return value is not None
    if op == "missing":
        return value is None
    expected = render(cond.get("value"), facts)  # permite comparar contra otro hecho: "{slot}"
    try:
        return OPS[op](value, expected)
    except (KeyError, TypeError):
        return False


def gather_facts(topic: Topic, base: dict, client: OpenAPIClient, on_step=None) -> dict:
    """Consulta cada hecho declarado. 404 = hecho ausente (None), no error."""
    facts = dict(base)
    for spec in topic.facts or []:
        params = render(spec.get("params", {}), facts)
        try:
            facts[spec["name"]] = client.call(spec["operation"], params)
        except NotFound:
            facts[spec["name"]] = None
        if on_step:
            on_step(spec["operation"], found=facts[spec["name"]] is not None)
    return facts


def evaluate(topic: Topic, facts: dict) -> CorrectionRule | None:
    for rule in topic.rules.filter(is_active=True).order_by("priority", "id"):
        if all(condition_ok(c, facts) for c in rule.conditions or []):
            return rule
    return None
