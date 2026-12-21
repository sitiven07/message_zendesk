"""
API v1 de widgets instalables (FR-08, SEC-A1-04).

- Pública: GET /widget/{key}/config — solo lo publicado (nunca orígenes ni borrador),
  CORS por widget, ETag/304 y caché de 60 s.
- Gestión (supervisores): /widgets/, /widgets/{id}/, publish, rollback y versions.
"""

from __future__ import annotations

import json

from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiResponse, extend_schema, inline_serializer
from rest_framework import generics, serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsSupervisor
from config.api_errors import ApiError
from config.cache import etag_for
from config.pagination import V1CursorPagination

from . import services
from .models import WidgetConfig, WidgetVersion


# ============================================================ pública
class PublicConfigView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]

    @extend_schema(
        tags=["widgets"],
        summary="Configuración pública de un widget publicado",
        responses={
            200: inline_serializer(
                "WidgetPublicConfig",
                {
                    "key": serializers.CharField(),
                    "version": serializers.IntegerField(),
                    "theme": serializers.DictField(),
                    "texts": serializers.DictField(),
                    "avatar_url": serializers.CharField(),
                },
            ),
            304: OpenApiResponse(description="Sin cambios (If-None-Match)."),
            404: OpenApiResponse(description="widget_not_found"),
        },
    )
    def get(self, request, key: str):
        entry = services.lookup(key)
        if entry is None:
            raise ApiError("widget_not_found", "El widget no existe o no está publicado.", http_status=404)
        body = services.public_config(entry)
        etag = etag_for(json.dumps(body, sort_keys=True, ensure_ascii=False))
        origin = request.headers.get("Origin", "")
        if request.headers.get("If-None-Match") == etag:
            response = Response(status=status.HTTP_304_NOT_MODIFIED)
        else:
            response = Response(body)
        response["ETag"] = etag
        response["Cache-Control"] = "public, max-age=60"
        response["Vary"] = "Origin"
        if origin and (services.origin_allowed(entry, origin) or services.widget_origin_ok(origin)):
            response["Access-Control-Allow-Origin"] = origin
        return response


# ============================================================ gestión
class WidgetSerializer(serializers.ModelSerializer):
    snippet = serializers.SerializerMethodField()
    draft = serializers.JSONField(required=False)

    class Meta:
        model = WidgetConfig
        fields = ["id", "public_key", "name", "draft", "published", "version", "published_at", "is_active"]
        fields += ["channel", "snippet", "created_at", "updated_at"]
        read_only_fields = ["id", "public_key", "published", "version", "published_at", "channel", "snippet"]
        read_only_fields += ["created_at", "updated_at"]

    def get_snippet(self, obj) -> str:
        return services.snippet(obj)


class WidgetListView(generics.ListCreateAPIView):
    permission_classes = [IsSupervisor]
    serializer_class = WidgetSerializer
    pagination_class = V1CursorPagination
    queryset = WidgetConfig.objects.all()

    @extend_schema(tags=["widgets"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(tags=["widgets"], responses={201: WidgetSerializer})
    def post(self, request, *args, **kwargs):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        widget = services.create(ser.validated_data["name"], user=request.user, draft=ser.validated_data.get("draft"))
        return Response(WidgetSerializer(widget).data, status=status.HTTP_201_CREATED)


class WidgetDetailView(generics.RetrieveUpdateAPIView):
    permission_classes = [IsSupervisor]
    serializer_class = WidgetSerializer
    queryset = WidgetConfig.objects.select_related("channel")
    http_method_names = ["get", "patch"]

    @extend_schema(tags=["widgets"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(tags=["widgets"])
    def patch(self, request, *args, **kwargs):
        widget = self.get_object()
        ser = self.get_serializer(widget, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        widget = services.update(
            widget, user=request.user, name=data.get("name"), draft=data.get("draft"), is_active=data.get("is_active")
        )
        return Response(WidgetSerializer(widget).data)


class WidgetPublishView(APIView):
    permission_classes = [IsSupervisor]

    @extend_schema(tags=["widgets"], request=None, responses={200: WidgetSerializer})
    def post(self, request, pk: int):
        widget = services.publish(get_object_or_404(WidgetConfig, pk=pk), user=request.user)
        return Response(WidgetSerializer(widget).data)


class RollbackSerializer(serializers.Serializer):
    version = serializers.IntegerField(min_value=1)


class WidgetRollbackView(APIView):
    permission_classes = [IsSupervisor]

    @extend_schema(tags=["widgets"], request=RollbackSerializer, responses={200: WidgetSerializer})
    def post(self, request, pk: int):
        ser = RollbackSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        widget = get_object_or_404(WidgetConfig, pk=pk)
        widget = services.rollback(widget, ser.validated_data["version"], user=request.user)
        return Response(WidgetSerializer(widget).data)


class WidgetVersionSerializer(serializers.ModelSerializer):
    class Meta:
        model = WidgetVersion
        fields = ["version", "config", "published_by", "published_at"]
        read_only_fields = fields


class WidgetVersionsView(generics.ListAPIView):
    permission_classes = [IsSupervisor]
    serializer_class = WidgetVersionSerializer
    pagination_class = V1CursorPagination

    def get_queryset(self):
        return WidgetVersion.objects.filter(widget_id=self.kwargs["pk"])

    @extend_schema(tags=["widgets"])
    def get(self, request, *args, **kwargs):
        get_object_or_404(WidgetConfig.objects.only("id"), pk=kwargs["pk"])
        return super().get(request, *args, **kwargs)
