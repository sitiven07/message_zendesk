from django.db import models
from django.db.models import Q


class Alert(models.Model):
    """Alerta operativa deduplicada por huella (BR-AL-01..06)."""

    class Severity(models.TextChoices):
        INFO = "info", "Info"
        WARNING = "warning", "Advertencia"
        CRITICAL = "critical", "Crítica"

    class Status(models.TextChoices):
        OPEN = "open", "Abierta"
        ACKED = "acked", "Reconocida"
        RESOLVED = "resolved", "Resuelta"

    SEVERITY_RANK = {Severity.INFO: 0, Severity.WARNING: 1, Severity.CRITICAL: 2}

    fingerprint = models.CharField(max_length=64, db_index=True)
    kind = models.CharField(max_length=40)
    severity = models.CharField(max_length=8, choices=Severity.choices)
    source = models.CharField(max_length=80)
    message = models.CharField(max_length=300)
    data = models.JSONField(default=dict, blank=True)
    auto_resolvable = models.BooleanField(default=False)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.OPEN, db_index=True)
    count = models.PositiveIntegerField(default=1)
    first_seen = models.DateTimeField()
    last_seen = models.DateTimeField()
    notified_at = models.DateTimeField(null=True, blank=True)
    acked_by = models.ForeignKey("accounts.Agent", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    acked_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(
        "accounts.Agent", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-last_seen", "-id"]
        indexes = [models.Index(fields=["status", "-last_seen"], name="alert_status_seen_idx")]
        constraints = [
            # Una sola alerta no resuelta por huella (dedupe O(1) por índice).
            models.UniqueConstraint(
                fields=["fingerprint"], condition=~Q(status="resolved"), name="uniq_unresolved_alert_fingerprint"
            )
        ]

    def __str__(self):
        return f"[{self.severity}] {self.kind} ×{self.count} ({self.status})"

    def as_event(self) -> dict:
        """Carga del evento WS `alert` (contrato congelado al cerrar U1)."""
        return {
            "id": self.id,
            "kind": self.kind,
            "severity": self.severity,
            "source": self.source,
            "message": self.message,
            "count": self.count,
            "status": self.status,
            "first_seen": self.first_seen.isoformat(),
            "last_seen": self.last_seen.isoformat(),
        }
