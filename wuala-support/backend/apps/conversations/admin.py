from django.contrib import admin

from .models import CannedResponse, Conversation, ConversationEvent, Customer, Message


class MessageInline(admin.TabularInline):
    model = Message
    extra = 0
    fields = ("created_at", "sender_type", "agent", "visibility", "body")
    readonly_fields = fields


class EventInline(admin.TabularInline):
    model = ConversationEvent
    extra = 0
    readonly_fields = ("created_at", "kind", "data")


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ("id", "customer", "status", "category", "topic", "attempts", "assigned_agent", "last_message_at")
    list_filter = ("status", "category", "required_level")
    search_fields = ("customer__name", "customer__email", "id")
    raw_id_fields = ("customer", "assigned_agent")
    inlines = [MessageInline, EventInline]


admin.site.register(Customer)
admin.site.register(CannedResponse)
