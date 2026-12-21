"""Handlers del webhook para contratos (BR-PR, tabla de handlers): se registran en ready()."""

from __future__ import annotations

from apps.integrations import services as integrations

from . import services
from .models import ContractValidation


def _validate_data(data: dict) -> list[str]:
    errors = []
    if not isinstance(data.get("contract"), str) or not data["contract"]:
        errors.append("data.contract: obligatorio (clave del contrato)")
    if not isinstance(data.get("input"), dict):
        errors.append("data.input: obligatorio (objeto)")
    conv = data.get("conversation_id")
    if conv is not None and (isinstance(conv, bool) or not isinstance(conv, int) or conv < 1):
        errors.append("data.conversation_id: entero positivo")
    return errors


def contract_validate(req) -> dict:
    data = req.payload["data"]
    try:
        validation = services.validate(
            data["contract"], data["input"], origin=ContractValidation.Origin.WEBHOOK, inbound_request=req
        )
    except services.ContractNotFound as exc:
        raise integrations.PermanentError("contract_not_found", "El contrato no existe o no está habilitado.") from exc
    return validation.as_result()


def contract_execute(req):
    data = req.payload["data"]
    try:
        validation = services.execute(
            data["contract"],
            data["input"],
            idempotency_key=f"wh:{req.integration_id}:{req.idempotency_key}",
            origin=ContractValidation.Origin.WEBHOOK,
            inbound_request=req,
            conversation_id=data.get("conversation_id"),
        )
    except services.ContractNotFound as exc:
        raise integrations.PermanentError("contract_not_found", "El contrato no existe o no está habilitado.") from exc
    except services.conversations.ServiceError as exc:
        raise integrations.PermanentError("conversation_not_found", "La conversación no existe.") from exc
    if validation.execution == ContractValidation.Execution.RUNNING:
        services.interrupted(validation)  # redelivery tras una caída: nunca se repite la escritura
        validation.refresh_from_db()
    if validation.execution == ContractValidation.Execution.PENDING_APPROVAL:
        return integrations.Pending(validation.as_result())
    return validation.as_result()


def register() -> None:
    integrations.register("contract.validate", validate=_validate_data, scope="contracts:validate")(contract_validate)
    integrations.register("contract.execute", validate=_validate_data, scope="contracts:execute")(contract_execute)
    integrations.on_correction_finished(services.correction_finished)
