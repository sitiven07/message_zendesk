"""
Fachada de contratos (S-2, BR-CT, BR-EX). Única puerta para validar y ejecutar.

Las llamadas a Wuala van SIEMPRE fuera de transacciones; los cambios de estado, en
transacciones cortas. Una ejecución `running` jamás se repite (BR-EX-05).
"""

from __future__ import annotations

import logging

from django.conf import settings
from django.db import IntegrityError, transaction

from apps.alerts import services as alerts
from apps.conversations import services as conversations
from apps.conversations.dispatch import safe_delay
from apps.integrations.models import Correction
from apps.integrations.openapi import IntegrationError, get_wuala_client
from apps.integrations.resilience import CircuitOpen, TransientError

from .engine import BudgetExceeded, ContractEngine, Outcome
from .models import Contract, ContractValidation
from .schema import input_violations

log = logging.getLogger(__name__)
V = ContractValidation


class ContractNotFound(Exception):
    pass


def get_contract(key: str) -> Contract:
    """BR-CT-01: solo la versión habilitada."""
    contract = Contract.objects.filter(key=key, enabled=True).first()
    if contract is None:
        raise ContractNotFound(key)
    return contract


def catalog() -> list[dict]:
    return [
        {
            "key": c.key,
            "version": c.version,
            "title": c.title,
            "description": c.description,
            "input_schema": c.input_schema,
            "executable": c.executable,
            "requires_approval": c.requires_approval,
        }
        for c in Contract.objects.filter(enabled=True).order_by("key")
    ]


# ============================================================ validación
def _run(contract: Contract, data: dict, *, budget_s: float | None) -> Outcome:
    violations = input_violations(contract.input_schema or {}, data)
    if violations:  # BR-CT-02: ni siquiera se abre el cliente de Wuala
        return Outcome("invalid", violations, {"input": data})
    with get_wuala_client() as client:
        return ContractEngine(client, budget_s=budget_s).evaluate(contract, data)


def _apply(validation: ContractValidation, outcome: Outcome) -> None:
    validation.status = outcome.status
    validation.violations = outcome.violations
    validation.facts = _jsonable(outcome.facts)
    validation.error_code = outcome.error_code
    validation.duration_ms = outcome.duration_ms
    validation.save(update_fields=["status", "violations", "facts", "error_code", "duration_ms"])
    if outcome.status == V.Status.ERROR:  # BR-CT-06
        alerts.raise_alert(
            "contract.error",
            severity="warning",
            source=f"contract:{validation.contract.key}",
            message=f"No se pudo validar {validation.contract.key}: {outcome.error_code}",
            data={"validation_id": str(validation.public_id), "error_code": outcome.error_code},
        )


def _jsonable(facts: dict) -> dict:
    import json

    return json.loads(json.dumps(facts, default=str))


def validate(
    key: str,
    data: dict,
    *,
    origin: str,
    inbound_request=None,
    conversation=None,
    by=None,
    budget_s: float | None = None,
) -> ContractValidation:
    """Valida sin ejecutar. Con presupuesto (consola/API) puede quedar `pending` y seguir en la cola."""
    contract = get_contract(key)
    validation = ContractValidation.objects.create(
        contract=contract,
        origin=origin,
        inbound_request=inbound_request,
        conversation=conversation,
        input=data,
        status=V.Status.PENDING,
        created_by=by,
    )
    try:
        outcome = _run(contract, data, budget_s=budget_s)
    except BudgetExceeded:
        from .tasks import complete_validation

        transaction.on_commit(lambda: safe_delay(complete_validation, validation.id, queue="ingest"))
        return validation
    _apply(validation, outcome)
    return validation


def complete_validation(validation_id: int) -> ContractValidation | None:
    """Continúa una validación `pending` sin presupuesto (cola `ingest`)."""
    validation = V.objects.select_related("contract").filter(pk=validation_id, status=V.Status.PENDING).first()
    if validation is None:
        return None
    _apply(validation, _run(validation.contract, validation.input, budget_s=None))
    return validation


# ============================================================ ejecución
def execute(
    key: str,
    data: dict,
    *,
    idempotency_key: str,
    origin: str,
    inbound_request=None,
    conversation_id: int | None = None,
    by=None,
) -> ContractValidation:
    """BR-EX-01..05. Repetir la clave devuelve la misma validación sin volver a validar."""
    existing = V.objects.select_related("contract").filter(idempotency_key=idempotency_key).first()
    if existing is not None:
        return existing
    contract = get_contract(key)
    conversation = conversations.get_conversation(conversation_id) if conversation_id else None
    try:
        with transaction.atomic():
            validation = ContractValidation.objects.create(
                contract=contract,
                origin=origin,
                inbound_request=inbound_request,
                conversation=conversation,
                input=data,
                status=V.Status.PENDING,
                idempotency_key=idempotency_key,
                created_by=by,
            )
    except IntegrityError:  # carrera con la misma clave
        return V.objects.select_related("contract").get(idempotency_key=idempotency_key)
    _apply(validation, _run(contract, data, budget_s=None))
    if validation.status != V.Status.VALID or not contract.executable:
        return validation  # BR-EX-01: nunca se ejecuta lo que no es válido
    if contract.requires_approval:
        return _propose(validation)
    return _execute_now(validation)


def _case_for(validation: ContractValidation):
    """Caso existente o uno nuevo de origen integración, directo a la cola (BR-CO-01)."""
    if validation.conversation_id:
        return conversations.get_conversation(validation.conversation_id, lock=True)
    data = validation.input or {}
    order_id = data.get("order_id", "")
    source = f"integration:{validation.inbound_request.integration_id}" if validation.inbound_request_id else "console"
    conv = conversations.open_conversation(
        name=f"Pedido {order_id}".strip() if order_id else validation.contract.title,
        external_id=f"{source}:{order_id}"[:120] if order_id else "",
        context={"source": source, "order_id": order_id, "validation_id": str(validation.public_id)},
        start_bot=False,
    )
    conversations.post_internal_note(conv, f"Solicitud de {validation.contract.key} para el pedido {order_id}")
    validation.conversation = conv
    return conversations.get_conversation(conv.id, lock=True)


@transaction.atomic
def _propose(validation: ContractValidation) -> ContractValidation:
    """BR-EX-03: Correction `proposed` + escalamiento a nivel 2; se decide con el flujo actual."""
    contract = validation.contract
    engine = ContractEngine(None)
    params, body = engine.action(contract, validation.facts)
    conv = _case_for(validation)
    correction = Correction.objects.create(
        conversation=conv,
        rule_name=contract.label,
        operation_id=contract.action_operation,
        params=params,
        body=body,
        facts=validation.facts,
        customer_message=contract.customer_message,
        status=Correction.Status.PROPOSED,
        idempotency_key=f"ctr:{validation.public_id}"[:80],
    )
    conversations.escalate(conv, reason=f"Aprobación requerida: {contract.title}", level=2, priority=2)
    validation.correction = correction
    validation.execution = V.Execution.PENDING_APPROVAL
    validation.save(update_fields=["conversation", "correction", "execution"])
    return validation


def _set_execution(validation_id: int, execution: str, result: dict | None = None, *, expect: str) -> bool:
    return bool(
        V.objects.filter(pk=validation_id, execution=expect).update(execution=execution, execution_result=result or {})
    )


def _execute_now(validation: ContractValidation) -> ContractValidation:
    """BR-EX-04: ejecución directa con Idempotency-Key, sin reintento de escritura."""
    if not _set_execution(validation.id, V.Execution.RUNNING, expect=V.Execution.NONE):
        validation.refresh_from_db()
        return validation  # otro proceso la tomó: nunca dos escrituras
    contract = validation.contract
    try:
        with get_wuala_client() as client:
            response = ContractEngine(client).execute(
                contract, validation.facts, idempotency_key=f"ctr:{validation.public_id}"
            )
        execution, result = V.Execution.EXECUTED, {"response": _jsonable(response)}
    except (IntegrationError, CircuitOpen, TransientError) as exc:
        execution, result = V.Execution.FAILED, {"error": str(exc)[:300]}
        alerts.raise_alert(
            "contract.execution_failed",
            severity="warning",
            source=f"contract:{contract.key}",
            message=f"Falló la ejecución de {contract.key}.",
            data={"validation_id": str(validation.public_id)},
        )
    _set_execution(validation.id, execution, result, expect=V.Execution.RUNNING)
    if validation.conversation_id:
        icon = "✅" if execution == V.Execution.EXECUTED else "❌"
        conversations.post_internal_note(
            conversations.get_conversation(validation.conversation_id), f"{icon} Contrato {contract.label}: {execution}"
        )
    validation.refresh_from_db()
    return validation


def interrupted(validation: ContractValidation) -> bool:
    """Una ejecución que quedó `running` (caída a mitad) se marca fallida, nunca se repite."""
    return _set_execution(
        validation.id,
        V.Execution.FAILED,
        {"error": "Ejecución interrumpida: verificar en Wuala antes de reintentar"},
        expect=V.Execution.RUNNING,
    )


# ============================================================ fin de una Correction (hook)
_FINAL = {
    Correction.Status.EXECUTED: V.Execution.EXECUTED,
    Correction.Status.FAILED: V.Execution.FAILED,
    Correction.Status.REJECTED: V.Execution.REJECTED,
}


def correction_finished(correction) -> None:
    """Hook registrado en integrations: actualiza la validación y completa el pedido de webhook."""
    from apps.integrations import services as integrations

    execution = _FINAL.get(correction.status)
    if execution is None or not correction.rule_name.startswith("contract:"):
        return
    validation = V.objects.select_related("contract").filter(correction_id=correction.id).first()
    if validation is None:
        return
    result = {"correction_status": correction.status}
    if correction.error:
        result["error"] = correction.error[:300]
    if not _set_execution(validation.id, execution, result, expect=V.Execution.PENDING_APPROVAL):
        return
    validation.refresh_from_db()
    if validation.inbound_request_id:
        integrations.finish_inbound(validation.inbound_request_id, status="done", result=validation.as_result())


def budget() -> float:
    return float(settings.INTEGRATION_PLATFORM["CONTRACT_BUDGET_S"])


# ============================================================ retención (BR-RT-01)
def purge(*, days: int | None = None, batch: int = 500, now=None) -> int:
    """Vacía `input`, `facts` y `execution_result` de validaciones antiguas, por lotes con update()."""
    from datetime import timedelta

    from django.utils import timezone

    days = int(settings.INTEGRATION_PLATFORM["RETENTION_DAYS"]) if days is None else days
    now = now or timezone.now()
    cutoff = now - timedelta(days=days)
    total = 0
    while True:
        ids = list(
            V.objects.filter(created_at__lt=cutoff, purged_at__isnull=True)
            .exclude(execution__in=(V.Execution.PENDING_APPROVAL, V.Execution.RUNNING))
            .values_list("id", flat=True)[:batch]
        )
        if not ids:
            return total
        total += V.objects.filter(id__in=ids).update(input={}, facts={}, execution_result={}, purged_at=now)
