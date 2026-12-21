"""Contratos de validación contra Wuala (C-05, FR-03): definición versionada y su historial."""

import uuid

from django.db import models
from django.db.models import Q


class Contract(models.Model):
    """Definición declarativa: input_schema → lookups GET → precondiciones → acción opcional."""

    key = models.CharField(max_length=60, db_index=True, help_text="p. ej. order.cancel")
    version = models.PositiveSmallIntegerField(default=1)
    title = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    enabled = models.BooleanField(default=True)
    input_schema = models.JSONField(default=dict)
    lookups = models.JSONField(default=list, blank=True)
    preconditions = models.JSONField(default=list, blank=True)
    action_operation = models.CharField(max_length=80, blank=True, help_text="Vacío = solo validación")
    action_params = models.JSONField(default=dict, blank=True)
    action_body = models.JSONField(default=dict, blank=True)
    requires_approval = models.BooleanField(default=True)
    customer_message = models.TextField(blank=True)
    created_by = models.ForeignKey("accounts.Agent", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["key", "-version"]
        constraints = [
            models.UniqueConstraint(fields=["key", "version"], name="uniq_contract_key_version"),
            models.UniqueConstraint(fields=["key"], condition=Q(enabled=True), name="uniq_contract_enabled_key"),
        ]

    def __str__(self):
        return f"{self.key}@v{self.version}"

    @property
    def label(self) -> str:
        return f"contract:{self.key}@v{self.version}"

    @property
    def executable(self) -> bool:
        return bool(self.action_operation)


class ContractValidation(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "En curso"
        VALID = "valid", "Válida"
        INVALID = "invalid", "Inválida"
        ERROR = "error", "Error"

    class Origin(models.TextChoices):
        WEBHOOK = "webhook", "Webhook"
        CONSOLE = "console", "Consola/API"
        CONVERSATION = "conversation", "Conversación"

    class Execution(models.TextChoices):
        NONE = "none", "Sin ejecución"
        PENDING_APPROVAL = "pending_approval", "Esperando aprobación"
        RUNNING = "running", "Ejecutando"
        EXECUTED = "executed", "Ejecutada"
        FAILED = "failed", "Falló"
        REJECTED = "rejected", "Rechazada"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    contract = models.ForeignKey(Contract, on_delete=models.PROTECT, related_name="validations")
    origin = models.CharField(max_length=12, choices=Origin.choices)
    inbound_request = models.ForeignKey(
        "integrations.InboundRequest", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    conversation = models.ForeignKey(
        "conversations.Conversation", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    input = models.JSONField(default=dict, blank=True)
    facts = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=8, choices=Status.choices, db_index=True)
    violations = models.JSONField(default=list, blank=True)
    error_code = models.CharField(max_length=40, blank=True)
    duration_ms = models.PositiveIntegerField(default=0)
    execution = models.CharField(max_length=16, choices=Execution.choices, default=Execution.NONE)
    execution_result = models.JSONField(default=dict, blank=True)
    correction = models.ForeignKey(
        "integrations.Correction", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    idempotency_key = models.CharField(max_length=120, unique=True, null=True, blank=True)
    created_by = models.ForeignKey("accounts.Agent", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    purged_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return f"{self.contract} {self.status}/{self.execution}"

    def facts_summary(self) -> dict:
        names = [lk["name"] for lk in self.contract.lookups or []]
        return {name: ("found" if (self.facts or {}).get(name) is not None else "missing") for name in names}

    def as_result(self) -> dict:
        result = {
            "validation_id": str(self.public_id),
            "contract": self.contract.key,
            "version": self.contract.version,
            "status": self.status,
            "violations": self.violations,
            "error_code": self.error_code or None,
            "facts_summary": self.facts_summary(),
            "duration_ms": self.duration_ms,
            "execution": self.execution,
        }
        if self.correction_id:
            result["correction_id"] = self.correction_id
        if self.conversation_id:
            result["conversation_id"] = self.conversation_id
        return result
