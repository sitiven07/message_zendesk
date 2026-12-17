"""Rutas de la API v1 (amendment-1). La API legada sigue en config/urls.py sin cambios (P10)."""

from django.urls import path

from apps.alerts import api_v1 as alerts
from apps.contracts import api_v1 as contracts
from apps.integrations import api_v1 as integrations

urlpatterns = [
    path("alerts/", alerts.AlertListView.as_view(), name="v1-alerts"),
    path("alerts/<int:pk>/ack", alerts.AlertAckView.as_view(), name="v1-alert-ack"),
    path("alerts/<int:pk>/resolve", alerts.AlertResolveView.as_view(), name="v1-alert-resolve"),
    path("integrations/", integrations.IntegrationListView.as_view(), name="v1-integrations"),
    path("integrations/<int:pk>/", integrations.IntegrationDetailView.as_view(), name="v1-integration"),
    path(
        "integrations/<int:pk>/signing-secret",
        integrations.SigningSecretView.as_view(),
        name="v1-integration-secret",
    ),
    path("integrations/<int:pk>/tokens/", integrations.TokenListView.as_view(), name="v1-tokens"),
    path(
        "integrations/<int:pk>/tokens/<int:token_id>/revoke",
        integrations.TokenRevokeView.as_view(),
        name="v1-token-revoke",
    ),
    path(
        "integrations/<int:pk>/tokens/<int:token_id>/rotate",
        integrations.TokenRotateView.as_view(),
        name="v1-token-rotate",
    ),
    path("hooks/inbound/", integrations.InboundHookView.as_view(), name="v1-hook-inbound"),
    path("hooks/requests/<uuid:request_id>/", integrations.InboundStatusView.as_view(), name="v1-hook-request"),
    path("contracts/", contracts.ContractListView.as_view(), name="v1-contracts"),
    path(
        "contracts/validations/<uuid:validation_id>/",
        contracts.ValidationDetailView.as_view(),
        name="v1-contract-validation",
    ),
    path("contracts/<str:key>/", contracts.ContractDetailView.as_view(), name="v1-contract"),
    path("contracts/<str:key>/disable", contracts.ContractDisableView.as_view(), name="v1-contract-disable"),
    path("contracts/<str:key>/validate", contracts.ContractValidateView.as_view(), name="v1-contract-validate"),
    path("contracts/<str:key>/execute", contracts.ContractExecuteView.as_view(), name="v1-contract-execute"),
    path("ops/metrics", integrations.OpsMetricsView.as_view(), name="v1-ops-metrics"),
]
