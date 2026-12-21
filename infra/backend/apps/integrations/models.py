import uuid

from django.db import models

from config.fields import EncryptedCharField


class Correction(models.Model):
    """
    Corrección aplicada (o propuesta) sobre la API de Wuala para un caso.
    Es la auditoría completa: qué regla aplicó, con qué datos, qué se llamó,
    quién aprobó y qué respondió la API.
    """

    class Status(models.TextChoices):
        PROPOSED = "proposed", "Pendiente de aprobación"
        APPROVED = "approved", "Aprobada (en cola)"
        RUNNING = "running", "Ejecutando"
        EXECUTED = "executed", "Ejecutada"
        FAILED = "failed", "Falló"
        REJECTED = "rejected", "Rechazada"

    conversation = models.ForeignKey("conversations.Conversation", on_delete=models.CASCADE, related_name="corrections")
    rule = models.ForeignKey("knowledge.CorrectionRule", null=True, on_delete=models.SET_NULL)
    rule_name = models.CharField(max_length=120)
    operation_id = models.CharField(max_length=80)
    params = models.JSONField(default=dict, blank=True)
    body = models.JSONField(default=dict, blank=True)
    facts = models.JSONField(default=dict, blank=True, help_text="Datos con los que se validó la regla")
    customer_message = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, db_index=True)
    response = models.JSONField(default=dict, blank=True)
    error = models.TextField(blank=True)
    decided_by = models.ForeignKey("accounts.Agent", null=True, blank=True, on_delete=models.SET_NULL)
    idempotency_key = models.CharField(
        max_length=80,
        unique=True,
        null=True,
        blank=True,
        help_text="corr:{conversación}:{seq}:{regla}; evita ejecutar dos veces la misma corrección",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    executed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return f"{self.rule_name} ({self.status})"

    def as_dict(self) -> dict:
        return {
            "id": self.id,
            "conversation_id": self.conversation_id,
            "rule": self.rule_name,
            "operation_id": self.operation_id,
            "params": self.params,
            "body": self.body,
            "facts": self.facts,
            "status": self.status,
            "response": self.response,
            "error": self.error,
            "decided_by": self.decided_by.display_name if self.decided_by_id else None,
            "created_at": self.created_at.isoformat(),
            "executed_at": self.executed_at.isoformat() if self.executed_at else None,
        }


# ============================================================ amendment-1 (U1)
# Plataforma de integración: sistemas externos (Slack, Wuala, herramientas) piden
# trabajo con un token Bearer por integración (FR-01/02). Ver domain-entities.md.


class Integration(models.Model):
    class Kind(models.TextChoices):
        SLACK = "slack", "Slack"
        WUALA = "wuala", "Wuala"
        GENERIC = "generic", "Genérica"

    name = models.CharField(max_length=80, unique=True)
    kind = models.CharField(max_length=16, choices=Kind.choices, default=Kind.GENERIC)
    callback_url = models.URLField(max_length=500, blank=True)
    require_signature = models.BooleanField(default=False, help_text="Exige HMAC en cada pedido (BR-WH-06)")
    # Cifrado en reposo (Fernet): debe poder leerse para verificar firmas (NFR-S16).
    signing_secret = EncryptedCharField(editable=False)
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey("accounts.Agent", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class IntegrationToken(models.Model):
    """Token Bearer `wst_<prefix>_<secreto>`: solo se guarda el SHA-256 del secreto (BR-TK-01)."""

    SCOPES = ("hooks:write", "contracts:validate", "contracts:execute", "requests:read")

    integration = models.ForeignKey(Integration, on_delete=models.CASCADE, related_name="tokens")
    prefix = models.CharField(max_length=8, unique=True)
    secret_hash = models.CharField(max_length=64)
    scopes = models.JSONField(default=list)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    grace_until = models.DateTimeField(null=True, blank=True, help_text="Fin de la gracia tras una rotación")
    last_used_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey("accounts.Agent", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return f"wst_{self.prefix}***"

    def is_active(self, now) -> bool:
        if self.revoked_at is not None or now >= self.expires_at:
            return False
        return self.grace_until is None or now < self.grace_until

    @property
    def masked(self) -> str:
        return f"wst_{self.prefix}***"


class InboundRequest(models.Model):
    """Pedido entrante por webhook: bandeja de entrada transaccional (P-RES-04)."""

    class Status(models.TextChoices):
        ACCEPTED = "accepted", "Aceptado"
        PROCESSING = "processing", "Procesando"
        DONE = "done", "Terminado"
        FAILED = "failed", "Falló"

    class CallbackStatus(models.TextChoices):
        NONE = "none", "Sin callback"
        PENDING = "pending", "Pendiente"
        DELIVERED = "delivered", "Entregado"
        EXHAUSTED = "exhausted", "Agotado"

    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    integration = models.ForeignKey(Integration, on_delete=models.PROTECT, related_name="requests")
    token_prefix = models.CharField(max_length=8, blank=True, help_text="Token usado (no repudio)")
    idempotency_key = models.CharField(max_length=120)
    type = models.CharField(max_length=40, db_index=True)
    payload = models.JSONField(default=dict, blank=True)
    callback_url = models.URLField(max_length=500, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACCEPTED)
    result = models.JSONField(default=dict, blank=True)
    error_code = models.CharField(max_length=40, blank=True)
    error = models.TextField(blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    awaiting_approval = models.BooleanField(default=False)
    callback_status = models.CharField(max_length=12, choices=CallbackStatus.choices, default=CallbackStatus.NONE)
    callback_attempts = models.PositiveSmallIntegerField(default=0)
    conversation = models.ForeignKey(
        "conversations.Conversation", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    received_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    purged_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-id"]
        indexes = [
            models.Index(fields=["status", "received_at"], name="inbound_status_recv_idx"),
            models.Index(fields=["integration", "received_at"], name="inbound_integ_recv_idx"),
        ]
        constraints = [
            models.UniqueConstraint(fields=["integration", "idempotency_key"], name="uniq_inbound_idempotency"),
        ]

    def __str__(self):
        return f"{self.type} {self.public_id} ({self.status})"

    @property
    def is_final(self) -> bool:
        return self.status in (self.Status.DONE, self.Status.FAILED)

    def as_public(self) -> dict:
        """Vista pública del pedido (GET /hooks/requests/{id}/ y cuerpo del callback)."""
        return {
            "request_id": str(self.public_id),
            "type": self.type,
            "status": self.status,
            "result": self.result,
            "error_code": self.error_code or None,
            "received_at": self.received_at.isoformat() if self.received_at else None,
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
            "callback_status": self.callback_status,
        }
