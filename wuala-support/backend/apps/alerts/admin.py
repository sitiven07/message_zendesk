from django.contrib import admin

from .models import Alert


@admin.register(Alert)
class AlertAdmin(admin.ModelAdmin):
    list_display = ("kind", "severity", "source", "status", "count", "last_seen")
    list_filter = ("status", "severity", "kind")
    search_fields = ("kind", "source", "message")
    readonly_fields = [f.name for f in Alert._meta.fields]
