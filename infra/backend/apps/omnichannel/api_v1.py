"""
API v1 del omnicanal (FR-07, SEC-A1-05).

- Webhook de Meta (público, autenticado por firma): GET/POST /channels/{kind}/webhook/.
- Gestión (supervisores, JWT): /channels/ y /channels/{id}/. Nunca expone secretos:
  solo el NOMBRE de cada variable y si está presente (`*_present`).
- Operación (agentes): GET /conversations/{id}/deliveries.
- Webhook de triaje N1 (POST /triage/inbound/): recibe mensajes de agentes externos
  (Chatwoot, N8N, Alpha State…), aplica triaje Nivel 1 y devuelve la respuesta del bot
  o escala al agente humano cuando el cliente lo solicita.
"""

from __future__ import annotations

import logging
import time

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema, inline_serializer
from rest_framework import generics, serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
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


# ============================================================ triaje N1
_triage_log = logging.getLogger("triage")


class TriageWebhookView(APIView):
    """
    POST /api/v1/triage/inbound/

    Webhook público para recibir mensajes de agentes externos (Chatwoot / N8N /
    Alpha State / cualquier integración HTTP).  Aplica triaje de Nivel 1:
      - Consulta de pedido, cancelación, cambio de franja → bot + Wuala API.
      - Preguntas informativas → IA (Claude) o respuesta de base de conocimiento.
      - Cliente insatisfecho o solicita humano → escalate() a la cola de agentes.

    Payload esperado (application/json):
    {
      "conversation_id": 123,          // id interno de conversación (opcional si se usa external_id)
      "external_id":     "wa:5730...", // id externo del hilo (opcional si se usa conversation_id)
      "message":         "quiero cancelar mi pedido 3059927",
      "sender_name":     "Juan",       // opcional, para abrir conversación si no existe
      "sender_phone":    "+573001234", // opcional
      "channel_id":      1             // opcional, id del Channel (omnicanal)
    }

    Respuesta:
    {
      "reply":     "✅ Tu pedido #3059927 ha sido cancelado...",
      "escalated": false
    }
    """

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [AnonRateThrottle]

    @extend_schema(
        tags=["triaje"],
        summary="Webhook de triaje N1 — recibe mensajes de agentes externos",
        request=inline_serializer(
            "TriageInbound",
            {
                "conversation_id": serializers.IntegerField(required=False),
                "external_id": serializers.CharField(required=False),
                "message": serializers.CharField(),
                "sender_name": serializers.CharField(required=False),
                "sender_phone": serializers.CharField(required=False),
                "channel_id": serializers.IntegerField(required=False),
            },
        ),
        responses={
            200: inline_serializer(
                "TriageOutbound",
                {"reply": serializers.CharField(), "escalated": serializers.BooleanField()},
            )
        },
    )
    def post(self, request):
        from apps.conversations import services as conv_services
        from apps.conversations.models import Conversation
        from apps.conversations.services import triage_process as triage_process

        text = (request.data.get("message") or "").strip()
        if not text:
            return Response(
                {"error": {"code": "missing_message", "message": "El campo 'message' es obligatorio."}},
                status=400,
            )

        conv_id = request.data.get("conversation_id")
        external_id = (request.data.get("external_id") or "").strip()
        sender_name = (request.data.get("sender_name") or "Cliente").strip()
        sender_phone = (request.data.get("sender_phone") or "").strip()
        channel_id = request.data.get("channel_id")

        # Resolver conversación
        conv: Conversation | None = None
        if conv_id:
            try:
                conv = conv_services.get_conversation(conv_id)
            except conv_services.ServiceError:
                pass

        if conv is None and external_id:
            customer = conv_services.find_customer(external_id)
            conv = conv_services.find_open_conversation(customer) if customer else None

        if conv is None:
            channel = None
            if channel_id:
                from .models import Channel as OmniChannel
                channel = OmniChannel.objects.filter(pk=channel_id).first()

            with transaction.atomic():
                conv = conv_services.open_conversation(
                    name=sender_name,
                    phone=sender_phone,
                    external_id=external_id or "",
                    start_bot=False,
                    channel=channel,
                    external_thread_id=(external_id or "")[:64],
                )

        # Guardar mensaje del cliente
        conv_services.post_customer_message(
            conv.id,
            body=text,
            client_msg_id=f"triage:{hash(text + str(conv.id)) & 0xFFFFFF:06x}",
        )

        # Ejecutar triaje
        try:
            result = triage_process(text, conv.context or {}, conversation_id=conv.id)
        except Exception:
            _triage_log.exception("triage.process error conv=%s", conv.id)
            return Response(
                {"reply": "Un momento, estamos teniendo dificultades. Inténtalo en unos segundos.", "escalated": False}
            )

        # Persistir contexto actualizado
        if result.updated_context is not None:
            new_ctx = {**(conv.context or {}), **result.updated_context}
            Conversation.objects.filter(pk=conv.id).update(context=new_ctx)

        # Guardar respuesta del bot
        conv_services.post_bot_message(conv, result.reply)

        # Escalar si es necesario
        if result.should_escalate:
            with transaction.atomic():
                fresh = conv_services.get_conversation(conv.id, lock=True)
                if fresh.bot_state != "human":
                    conv_services.escalate(
                        fresh,
                        reason=result.escalation_reason or "Triaje N1: escalado a humano",
                    )
            _triage_log.info("escalated conv=%s reason=%s", conv.id, result.escalation_reason)

        return Response({"reply": result.reply, "escalated": result.should_escalate})
