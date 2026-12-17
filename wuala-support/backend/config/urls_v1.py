"""Rutas de la API v1 (amendment-1). La API legada sigue en config/urls.py sin cambios (P10)."""

from django.urls import path

from apps.alerts import api_v1 as alerts

urlpatterns = [
    path("alerts/", alerts.AlertListView.as_view(), name="v1-alerts"),
    path("alerts/<int:pk>/ack", alerts.AlertAckView.as_view(), name="v1-alert-ack"),
    path("alerts/<int:pk>/resolve", alerts.AlertResolveView.as_view(), name="v1-alert-resolve"),
]
