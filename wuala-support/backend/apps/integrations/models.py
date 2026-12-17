from django.db import models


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
