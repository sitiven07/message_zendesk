from django.contrib import admin

from .models import Correction, InboundRequest, Integration, IntegrationToken


@admin.register(Correction)
class CorrectionAdmin(admin.ModelAdmin):
    list_display = ("id", "conversation", "rule_name", "operation_id", "status", "decided_by", "created_at")
    list_filter = ("status", "operation_id")
    readonly_fields = [f.name for f in Correction._meta.fields]


# ---- amendment-1: plataforma de integración (sin mostrar hashes ni secretos, BR-TK-02)
@admin.register(Integration)
class IntegrationAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "is_active", "require_signature", "created_at")
    list_filter = ("kind", "is_active")
    search_fields = ("name",)
    exclude = ("signing_secret",)
    readonly_fields = ("created_by", "created_at", "updated_at")

    def has_add_permission(self, request):
        return False  # se crean por la API v1, que genera y muestra el secreto una sola vez


@admin.register(IntegrationToken)
class IntegrationTokenAdmin(admin.ModelAdmin):
    list_display = ("masked", "integration", "expires_at", "revoked_at", "last_used_at")
    list_filter = ("integration",)
    exclude = ("secret_hash",)
    readonly_fields = ("integration", "prefix", "scopes", "expires_at", "grace_until", "last_used_at", "created_by")

    def has_add_permission(self, request):
        return False  # se emiten por la API v1 (el token completo se ve una sola vez)


@admin.register(InboundRequest)
class InboundRequestAdmin(admin.ModelAdmin):
    list_display = ("public_id", "integration", "type", "status", "callback_status", "received_at")
    list_filter = ("status", "type", "callback_status", "integration")
    search_fields = ("public_id", "idempotency_key")
    readonly_fields = [f.name for f in InboundRequest._meta.fields]

    def has_add_permission(self, request):
        return False
