"""
Widget instalable (FR-08, U2): borrador editable, versión publicada e historial inmutable.

La `public_key` NO es secreta (va en el snippet): la protección son los orígenes
permitidos (frame-ancestors y la comprobación de la sesión, BR-WG-02/05/06).
"""

from __future__ import annotations

import base64
import secrets

from django.conf import settings
from django.db import models


def new_public_key() -> str:
    return "wk_" + base64.b32encode(secrets.token_bytes(10)).decode().lower()


class WidgetConfig(models.Model):
    public_key = models.CharField(max_length=20, unique=True, default=new_public_key, editable=False)
    name = models.CharField(max_length=80, unique=True)
    channel = models.OneToOneField("omnichannel.Channel", on_delete=models.PROTECT, related_name="widget")
    draft = models.JSONField(default=dict, blank=True)
    published = models.JSONField(default=dict, blank=True)
    version = models.PositiveIntegerField(default=0)
    published_at = models.DateTimeField(null=True, blank=True)
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.public_key})"

    @property
    def is_published(self) -> bool:
        return self.version > 0 and bool(self.published)

    @property
    def allowed_origins(self) -> list[str]:
        return list(self.published.get("allowed_origins") or [])


class WidgetVersion(models.Model):
    widget = models.ForeignKey(WidgetConfig, on_delete=models.CASCADE, related_name="versions")
    version = models.PositiveIntegerField()
    config = models.JSONField(default=dict)
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    published_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-version"]
        constraints = [models.UniqueConstraint(fields=["widget", "version"], name="uniq_widget_version")]

    def __str__(self):
        return f"{self.widget_id} v{self.version}"
