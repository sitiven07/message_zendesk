"""Rutas de la API v1 (amendment-1). La API legada sigue en config/urls.py sin cambios (P10)."""

from django.urls import path

from apps.alerts import api_v1 as alerts
from apps.contracts import api_v1 as contracts
from apps.conversations import api_v1 as tickets
from apps.integrations import api_v1 as integrations
from apps.omnichannel import api_v1 as channels
from apps.widgets import api_v1 as widgets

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
    # U2: omnicanal
    path("triage/inbound/", channels.TriageWebhookView.as_view(), name="v1-triage-inbound"),
    path("channels/", channels.ChannelListView.as_view(), name="v1-channels"),
    path("channels/<int:pk>/", channels.ChannelDetailView.as_view(), name="v1-channel"),
    path("channels/<str:kind>/webhook/", channels.ChannelWebhookView.as_view(), name="v1-channel-webhook"),
    path(
        "conversations/<int:pk>/deliveries",
        channels.ConversationDeliveriesView.as_view(),
        name="v1-conversation-deliveries",
    ),
    # U2: widgets instalables
    path("widgets/", widgets.WidgetListView.as_view(), name="v1-widgets"),
    path("widgets/<int:pk>/", widgets.WidgetDetailView.as_view(), name="v1-widget"),
    path("widgets/<int:pk>/publish", widgets.WidgetPublishView.as_view(), name="v1-widget-publish"),
    path("widgets/<int:pk>/rollback", widgets.WidgetRollbackView.as_view(), name="v1-widget-rollback"),
    path("widgets/<int:pk>/versions", widgets.WidgetVersionsView.as_view(), name="v1-widget-versions"),
    path("widget/<str:key>/config", widgets.PublicConfigView.as_view(), name="v1-widget-config"),
    path("ops/metrics", integrations.OpsMetricsView.as_view(), name="v1-ops-metrics"),
    # Tickets de soporte
    path("tickets/", tickets.TicketListView.as_view(), name="v1-tickets"),
    path("tickets/<int:pk>/", tickets.TicketDetailView.as_view(), name="v1-ticket"),
    path("tickets/<int:pk>/notes/", tickets.TicketNotesView.as_view(), name="v1-ticket-notes"),
]
