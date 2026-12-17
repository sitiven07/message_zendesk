"""
Motor de contratos (LC-10, BR-CT-02..04, BR-EX-04). Sin BD: recibe la definición y un
cliente OpenAPI; devuelve un `Outcome`. Así se prueba aislado con el mock de Wuala.

Complejidad: O(L + P) llamadas/evaluaciones (L lookups, P precondiciones); el esquema
de entrada viene compilado de caché.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field

from django.conf import settings

from apps.integrations.openapi import NotFound
from apps.integrations.resilience import CircuitOpen, IntegrationError, TransientError
from apps.integrations.rules import condition_ok, render

from .schema import input_violations


class BudgetExceeded(Exception):
    """Los lookups no terminaron dentro del presupuesto (BR-CT-05): se sigue en la cola."""


@dataclass(slots=True)
class Outcome:
    status: str  # valid | invalid | error
    violations: list[dict] = field(default_factory=list)
    facts: dict = field(default_factory=dict)
    error_code: str = ""
    duration_ms: int = 0


class ContractEngine:
    def __init__(self, client, *, budget_s: float | None = None, clock: Callable[[], float] | None = None):
        self.client = client
        self.budget_s = budget_s
        self.clock = clock or time.monotonic

    # ------------------------------------------------------------ validación
    def evaluate(self, contract, data: dict) -> Outcome:
        start = self.clock()
        outcome = self._evaluate(contract, data, start)
        outcome.duration_ms = int((self.clock() - start) * 1000)
        return outcome

    def _evaluate(self, contract, data: dict, start: float) -> Outcome:
        violations = input_violations(contract.input_schema or {}, data)
        if violations:  # BR-CT-02: entrada inválida → sin llamar a Wuala
            return Outcome("invalid", violations, {"input": data})
        facts: dict = {"input": data}
        try:
            for lk in contract.lookups or []:
                facts[lk["name"]] = self._lookup(lk, facts, start)
        except (TransientError, CircuitOpen) as exc:
            if self._over_budget(start):
                raise BudgetExceeded from exc
            return Outcome("error", [], facts, error_code="wuala_unavailable")
        except IntegrationError:
            return Outcome("error", [], facts, error_code="wuala_error")
        failed = [  # BR-CT-04: todas, sin cortar en la primera
            {"code": c["code"], "message": c["message"], "path": c["fact"]}
            for c in contract.preconditions or []
            if not condition_ok(c, facts)
        ]
        return Outcome("invalid" if failed else "valid", failed, facts)

    def _over_budget(self, start: float) -> bool:
        return self.budget_s is not None and self.clock() - start >= self.budget_s

    def _lookup(self, lk: dict, facts: dict, start: float):
        timeout = None
        if self.budget_s is not None:
            remaining = self.budget_s - (self.clock() - start)
            if remaining <= 0:
                raise BudgetExceeded
            timeout = min(float(settings.INTEGRATIONS["HTTP_TIMEOUT"]), remaining)
        try:
            return self.client.call(lk["operation"], render(lk.get("params", {}), facts), timeout=timeout)
        except NotFound:  # BR-CT-03: un 404 es un hecho ausente, no un error
            return None

    # ------------------------------------------------------------ ejecución
    def action(self, contract, facts: dict) -> tuple[dict, dict]:
        """Parámetros y cuerpo renderizados de la acción (BR-EX-03/04)."""
        return render(contract.action_params or {}, facts), render(contract.action_body or {}, facts)

    def execute(self, contract, facts: dict, *, idempotency_key: str) -> dict:
        """Escritura sin reintento (regla existente): la propaga el cliente con Idempotency-Key."""
        params, body = self.action(contract, facts)
        return self.client.call(contract.action_operation, params, body or None, idempotency_key=idempotency_key)
