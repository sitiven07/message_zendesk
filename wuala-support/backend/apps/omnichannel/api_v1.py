"""
API v1 del omnicanal (FR-07, SEC-A1-05).

- Webhook de Meta (público, autenticado por firma): GET/POST /channels/{kind}/webhook/.
- Gestión (supervisores, JWT): /channels/ y /channels/{id}/. Nunca expone secretos:
  solo el NOMBRE de cada variable y si está presente (`*_present`).
- Operación (agentes): GET /conversations/{id}/deliveries.
"""

from __future__ import annotations

import logging
import time

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema, inline_serializer
from rest_framework import generics, serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsAgent, IsSupervisor
from config import metrics
from config.pagination import V1CursorPagination

from . import ingest, services
from .models import Channel

audit = logging.getLogger("audit")


# ============================================================ webhook de Meta
class ChannelWebhookView(APIView):
    """BR-IN-01..05: verificación (GET) y recepción firmada (POST). Sin I/O externo."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    @extend_schema(
        tags=["canales"],
        summary="Verificación del webhook de Meta",
        parameters=[
            OpenApiParameter("hub.mode", str, required=True),
            OpenApiParameter("hub.verify_token", str, required=True),
            OpenApiParameter("hub.challenge", str, required=True),
        ],
        responses={200: OpenApiResponse(description="El `hub.challenge` en texto plano.")},
    )
    def get(self, request, kind: str):
        challenge = ingest.verify_challenge(kind, request.query_params)
        return HttpResponse(challenge, content_type="text/plain; charset=utf-8")

    @extend_schema(
        tags=["canales"],
        summary="Recepción de eventos de Meta (firma X-Hub-Signature-256)",
        request=inline_serializer("MetaWebhook", {"object": serializers.CharField()}),
        responses={200: inline_serializer("MetaWebhookAck", {"accepted": serializers.IntegerField()})},
    )
    def post(self, request, kind: str):
        t0 = time.perf_counter()
        ingest.adapter_for(kind)
        ingest.check_capacity()
        body = ingest.read_body(request)
        doc = ingest.parse_json(body)
        entry_ids = ingest.adapter_for(kind).entry_ids(doc)
        try:
            channels = ingest.verified_channels(kind, entry_ids, body, request.headers.get("X-Hub-Signature-256"))
        except Exception:
            metrics.incr("channels.rejected")
            raise
        if not channels:
            metrics.incr("channels.ignored")
            return Response({"accepted": 0})
        ids = ingest.accept(kind, doc, channels)
        metrics.incr("channels.accepted", len(ids))
        metrics.observe_latency("channels", (time.perf_counter() - t0) * 1000)  # solo la aceptación
        ingest.schedule(ids)
        return Response({"accepted": len(ids)})


# ============================================================ gestión
CLEAN_FIELDS = ("kind", "external_id", "token_env", "app_secret_env", "verify_token_env")


class ChannelSerializer(serializers.ModelSerializer):
    env_present = serializers.SerializerMethodField()

    class Meta:
        model = Channel
        fields = ["id", "kind", "name", "external_id", "config", "token_env", "app_secret_env"]
        fields += ["verify_token_env", "is_active", "env_present", "created_at", "updated_at"]
        read_only_fields = ["id", "env_present", "created_at", "updated_at"]

    def get_env_present(self, obj) -> dict[str, bool]:
        return obj.env_present()

    def validate_kind(self, value):
        if self.instance is not None and value != self.instance.kind:
            raise serializers.ValidationError("El tipo de canal no se puede cambiar.")
        if self.instance is None and value not in Channel.EXTERNAL_KINDS:
            raise serializers.ValidationError("Los canales web se crean desde los widgets.")
        return value

    def validate_config(self, value):
        if not isinstance(value, dict) or len(str(value)) > 2000:
            raise serializers.ValidationError("Objeto JSON de máximo 2000 caracteres.")
        lowered = " ".join(str(k).lower() for k in value)
        if any(word in lowered for word in ("token", "secret", "password")):
            raise serializers.ValidationError("config no guarda secretos: use las variables *_env.")
        return value

    def validate(self, attrs):
        base = {f: getattr(self.instance, f) for f in CLEAN_FIELDS} if self.instance else {}
        candidate = Channel(**{**base, **{k: v for k, v in attrs.items() if k in CLEAN_FIELDS}})
        try:
            candidate.clean()
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.message_dict) from exc
        return attrs


class ChannelListView(generics.ListCreateAPIView):
    permission_classes = [IsSupervisor]
    serializer_class = ChannelSerializer
    pagination_class = V1CursorPagination
    queryset = Channel.objects.all()

    @extend_schema(tags=["canales"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(tags=["canales"], responses={201: ChannelSerializer})
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)

    def perform_create(self, serializer):
        channel = serializer.save(created_by=self.request.user)
        audit.info("canal creado", extra={"channel_id": channel.id, "user_id": self.request.user.id})


class ChannelDetailView(generics.RetrieveUpdateAPIView):
    permission_classes = [IsSupervisor]
    serializer_class = ChannelSerializer
    queryset = Channel.objects.all()
    http_method_names = ["get", "patch"]

    @extend_schema(tags=["canales"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(tags=["canales"])
    def patch(self, request, *args, **kwargs):
        return super().patch(request, *args, **kwargs)

    def perform_update(self, serializer):
        channel = serializer.save()
        audit.info("canal editado", extra={"channel_id": channel.id, "user_id": self.request.user.id})


class DeliverySerializer(serializers.Serializer):
    message_id = serializers.IntegerField()
    conversation_id = serializers.IntegerField()
    status = serializers.CharField()
    external_id = serializers.CharField(help_text="Id del mensaje en Meta (cruza los acuses).")
    error_code = serializers.CharField()
    updated_at = serializers.DateTimeField()


class ConversationDeliveriesView(APIView):
    permission_classes = [IsAgent]

    @extend_schema(
        tags=["canales"],
        responses={200: inline_serializer("Deliveries", {"results": DeliverySerializer(many=True)})},
    )
    def get(self, request, pk: int):
        from apps.conversations.models import Conversation

        get_object_or_404(Conversation.objects.only("id"), pk=pk)
        return Response({"results": services.deliveries_for(pk)}, status=status.HTTP_200_OK)
