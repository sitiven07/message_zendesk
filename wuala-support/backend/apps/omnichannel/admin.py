from django.contrib import admin

from .models import Channel, ChannelInbound, OutboundDelivery


@admin.register(Channel)
class ChannelAdmin(admin.ModelAdmin):
    """Muestra el NOMBRE de cada variable y si está presente, nunca su valor (BR-CH-02)."""

    list_display = ("name", "kind", "external_id", "is_active", "credentials")
    list_filter = ("kind", "is_active")
    search_fields = ("name", "external_id")
    readonly_fields = ("created_by", "created_at", "updated_at", "credentials")

    @admin.display(description="Variables presentes")
    def credentials(self, obj):
        if not obj.is_external:
            return "—"
        present = obj.env_present()
        return ", ".join(f"{k.removesuffix('_present')}: {'sí' if v else 'NO'}" for k, v in present.items())


@admin.register(ChannelInbound)
class ChannelInboundAdmin(admin.ModelAdmin):
    list_display = ("id", "channel", "kind", "status", "error_code", "received_at")
    list_filter = ("status", "kind", "channel")
    search_fields = ("external_id", "thread_id")
    readonly_fields = [f.name for f in ChannelInbound._meta.fields]

    def has_add_permission(self, request):
        return False


@admin.register(OutboundDelivery)
class OutboundDeliveryAdmin(admin.ModelAdmin):
    list_display = ("id", "message", "channel", "status", "attempts", "error_code", "updated_at")
    list_filter = ("status", "channel")
    readonly_fields = [f.name for f in OutboundDelivery._meta.fields]

    def has_add_permission(self, request):
        return False
