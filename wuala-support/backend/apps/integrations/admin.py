from django.contrib import admin

from .models import Correction


@admin.register(Correction)
class CorrectionAdmin(admin.ModelAdmin):
    list_display = ("id", "conversation", "rule_name", "operation_id", "status", "decided_by", "created_at")
    list_filter = ("status", "operation_id")
    readonly_fields = [f.name for f in Correction._meta.fields]
