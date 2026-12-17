from django.contrib import admin

from .models import Agent


@admin.register(Agent)
class AgentAdmin(admin.ModelAdmin):
    list_display = ("user", "level", "status", "max_concurrent", "is_supervisor", "last_seen_at")
    list_filter = ("status", "level", "is_supervisor")
    filter_horizontal = ("categories",)
