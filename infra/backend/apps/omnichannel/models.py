"""
Canales externos (FR-07, U2): WhatsApp, Messenger y el canal web de cada widget.

- `Channel` guarda solo NOMBRES de variables de entorno, nunca credenciales (BR-CH-02).
- `ChannelInbound` es la bandeja de entrada de Meta: efecto una sola vez (BR-IN-06).
- `OutboundDelivery` sigue cada mensaje enviado a un canal externo (BR-OUT-09).
"""

from __future__ import annotations

import os
import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

ENV_NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]{2,63}$")
SECRET_FIELDS = ("token_env", "app_secret_env", "verify_token_env")


class Channel(models.Model):
    class Kind(models.TextChoices):
        WEB = "web", "Web (widget)"
        WHATSAPP = "whatsapp", "WhatsApp"
        MESSENGER = "messenger", "Messenger"

    EXTERNAL_KINDS = (Kind.WHATSAPP, Kind.MESSENGER)

    kind = models.CharField(max_length=12, choices=Kind.choices)
    name = models.CharField(max_length=80, unique=True)
    external_id = models.CharField(
        max_length=64, blank=True, help_text="phone_number_id (WhatsApp) o page_id (Messenger); vacío en web"
    )
    config = models.JSONField(default=dict, blank=True, help_text="Datos NO secretos (número visible…)")
    token_env = models.CharField(max_length=64, blank=True, help_text="Nombre de la variable con el token")
    app_secret_env = models.CharField(max_length=64, blank=True, help_text="Nombre de la variable con el app secret")
    verify_token_env = models.CharField(max_length=64, blank=True, help_text="Nombre de la variable de verificación")
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["kind", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["kind", "external_id"], condition=~Q(external_id=""), name="uniq_channel_external_id"
            )
        ]

    def __str__(self):
        return f"{self.name} ({self.kind})"

    @property
    def is_external(self) -> bool:
        return self.kind in self.EXTERNAL_KINDS

    def clean(self):
        errors = {}
        for field in SECRET_FIELDS:
            value = getattr(self, field)
            if self.is_external and not value:
                errors[field] = "Obligatorio en canales de Meta."
            elif value and not ENV_NAME_RE.match(value):
                errors[field] = "Nombre de variable de entorno (MAYÚSCULAS, dígitos y _)."
        if self.is_external and not self.external_id:
            errors["external_id"] = "Obligatorio en canales de Meta."
        if errors:
            raise ValidationError(errors)

    def secret(self, field: str) -> str:
        """Valor de la variable referida (o "" si falta: el canal queda mal configurado)."""
        name = getattr(self, field)
        return os.environ.get(name, "") if name else ""

    def env_present(self) -> dict[str, bool]:
        return {f"{f}_present": bool(self.secret(f)) for f in SECRET_FIELDS}

    def as_ref(self) -> dict:
        return {"id": self.id, "kind": self.kind, "name": self.name}


class ChannelInbound(models.Model):
    class Kind(models.TextChoices):
        MESSAGE = "message", "Mensaje"
        STATUS = "status", "Acuse"

    class Status(models.TextChoices):
        ACCEPTED = "accepted", "Aceptado"
        PROCESSING = "processing", "Procesando"
        DONE = "done", "Hecho"
        FAILED = "failed", "Fallido"
        IGNORED = "ignored", "Ignorado"

    FINAL = (Status.DONE, Status.FAILED, Status.IGNORED)

    channel = models.ForeignKey(Channel, on_delete=models.PROTECT, related_name="inbound")
    external_id = models.CharField(max_length=128)
    kind = models.CharField(max_length=8, choices=Kind.choices)
    thread_id = models.CharField(max_length=64)
    payload = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACCEPTED)
    attempts = models.PositiveSmallIntegerField(default=0)
    error_code = models.CharField(max_length=40, blank=True)
    conversation = models.ForeignKey(
        "conversations.Conversation", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    received_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    purged_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["id"]
        constraints = [models.UniqueConstraint(fields=["channel", "external_id"], name="uniq_channel_inbound")]
        indexes = [models.Index(fields=["status", "received_at"], name="chin_status_idx")]

    def __str__(self):
        return f"{self.kind} {self.external_id} ({self.status})"

    @property
    def is_final(self) -> bool:
        return self.status in self.FINAL


class OutboundDelivery(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pendiente"
        SENT = "sent", "Enviado"
        DELIVERED = "delivered", "Entregado"
        READ = "read", "Leído"
        FAILED = "failed", "No entregado"
        BLOCKED_WINDOW = "blocked_window", "Fuera de la ventana de 24 h"

    message = models.OneToOneField("conversations.Message", on_delete=models.CASCADE, related_name="delivery")
    conversation = models.ForeignKey("conversations.Conversation", on_delete=models.CASCADE, related_name="+")
    channel = models.ForeignKey(Channel, on_delete=models.PROTECT, related_name="deliveries")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    external_id = models.CharField(max_length=128, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    error_code = models.CharField(max_length=40, blank=True)
    error = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["external_id"], condition=~Q(external_id=""), name="uniq_delivery_ext")
        ]
        indexes = [models.Index(fields=["conversation", "status", "id"], name="delivery_conv_idx")]

    def __str__(self):
        return f"msg={self.message_id} {self.status}"

    def as_dict(self) -> dict:
        return {
            "message_id": self.message_id,
            "conversation_id": self.conversation_id,
            "status": self.status,
            "external_id": self.external_id,
            "error_code": self.error_code,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
