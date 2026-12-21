from django.contrib import admin

from .models import WidgetConfig, WidgetVersion


class WidgetVersionInline(admin.TabularInline):
    model = WidgetVersion
    extra = 0
    can_delete = False
    readonly_fields = ("version", "config", "published_by", "published_at")

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(WidgetConfig)
class WidgetConfigAdmin(admin.ModelAdmin):
    """Lectura y activación. La edición del borrador y la publicación van por la API v1 (valida AA y orígenes)."""

    list_display = ("name", "public_key", "version", "is_active", "published_at")
    list_filter = ("is_active",)
    search_fields = ("name", "public_key")
    readonly_fields = ("public_key", "channel", "draft", "published", "version", "published_at", "published_by")
    readonly_fields += ("created_by", "created_at", "updated_at")
    inlines = [WidgetVersionInline]

    def has_add_permission(self, request):
        return False
