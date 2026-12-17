"""API v1 de alertas (C-06): listado por cursor y acciones ack/resolve para agentes."""

from __future__ import annotations

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsAgent
from config.api_errors import ApiError
from config.pagination import V1CursorPagination

from . import services
from .models import Alert


class AlertSerializer(serializers.ModelSerializer):
    acked_by = serializers.CharField(source="acked_by.display_name", default=None, read_only=True)
    resolved_by = serializers.CharField(source="resolved_by.display_name", default=None, read_only=True)

    class Meta:
        model = Alert
        fields = [
            "id",
            "kind",
            "severity",
            "source",
            "message",
            "data",
            "status",
            "count",
            "auto_resolvable",
            "first_seen",
            "last_seen",
            "acked_by",
            "acked_at",
            "resolved_by",
            "resolved_at",
        ]
        read_only_fields = fields


class AlertListView(generics.ListAPIView):
    permission_classes = [IsAgent]
    serializer_class = AlertSerializer
    pagination_class = V1CursorPagination

    @extend_schema(
        tags=["alertas"],
        parameters=[
            OpenApiParameter("status", str, enum=[s.value for s in Alert.Status]),
            OpenApiParameter("severity", str, enum=[s.value for s in Alert.Severity]),
        ],
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        qs = Alert.objects.select_related("acked_by__user", "resolved_by__user")
        status = self.request.query_params.get("status")
        severity = self.request.query_params.get("severity")
        if status:
            if status not in Alert.Status.values:
                raise ApiError("invalid_input", "Estado inválido.", http_status=422, details={"status": status})
            qs = qs.filter(status=status)
        if severity:
            if severity not in Alert.Severity.values:
                raise ApiError("invalid_input", "Severidad inválida.", http_status=422, details={"severity": severity})
            qs = qs.filter(severity=severity)
        return qs


class _AlertAction(APIView):
    permission_classes = [IsAgent]
    action = ""

    @extend_schema(tags=["alertas"], request=None, responses=AlertSerializer)
    def post(self, request, pk: int):
        agent = getattr(request.user, "agent", None)
        try:
            alert = getattr(services, self.action)(pk, by=agent)
        except services.AlertNotFound as exc:
            raise ApiError("not_found", "La alerta no existe.", http_status=404) from exc
        return Response(AlertSerializer(alert).data)


class AlertAckView(_AlertAction):
    action = "ack"


class AlertResolveView(_AlertAction):
    action = "resolve"
