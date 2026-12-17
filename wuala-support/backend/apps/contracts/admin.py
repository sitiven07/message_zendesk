from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError

from apps.integrations.openapi import _cached_spec

from .models import Contract, ContractValidation
from .schema import validate_definition


class ContractForm(forms.ModelForm):
    class Meta:
        model = Contract
        fields = [
            "key",
            "version",
            "title",
            "description",
            "enabled",
            "input_schema",
            "lookups",
            "preconditions",
            "action_operation",
            "action_params",
            "action_body",
            "requires_approval",
            "customer_message",
        ]

    def clean(self):
        cleaned = super().clean()
        candidate = Contract(**{k: v for k, v in cleaned.items() if k in {f.name for f in Contract._meta.fields}})
        try:
            validate_definition(candidate, _cached_spec())
        except ValidationError as exc:
            raise ValidationError(exc.messages) from exc
        return cleaned


@admin.register(Contract)
class ContractAdmin(admin.ModelAdmin):
    form = ContractForm
    list_display = ("key", "version", "title", "enabled", "requires_approval", "action_operation")
    list_filter = ("enabled", "requires_approval")
    search_fields = ("key", "title")


@admin.register(ContractValidation)
class ContractValidationAdmin(admin.ModelAdmin):
    list_display = ("public_id", "contract", "origin", "status", "execution", "duration_ms", "created_at")
    list_filter = ("status", "execution", "origin")
    readonly_fields = [f.name for f in ContractValidation._meta.fields]

    def has_add_permission(self, request):
        return False
