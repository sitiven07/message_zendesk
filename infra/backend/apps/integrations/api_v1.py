"""
API v1 de la plataforma de integración (C-02, C-03, FR-01, FR-02, NFR-O2).

- Gestión (supervisores, JWT): integraciones y tokens (emitir, revocar, rotar).
- Webhook (token Bearer `wst_`): POST /hooks/inbound/ y GET /hooks/requests/{id}/.
- Operación (agentes): GET /ops/metrics.
"""

from __future__ import annotations

import logging
import secrets
import time

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema, inline_serializer
from rest_framework import generics, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsAgent, IsSupervisor
from config import metrics
from config.api_errors import ApiError
from config.pagination import V1CursorPagination

from . import ingest, tokens
from .auth import HasScope, IntegrationTokenAuthentication, check_rate, integration_token
from .models import InboundRequest, Integration, IntegrationToken

audit = logging.getLogger("audit")


def _agent(request):
    return getattr(request.user, "agent", None)


# ============================================================ serializadores
class TokenSerializer(serializers.ModelSerializer):
    token = serializers.CharField(source="masked", read_only=True)
    active = serializers.SerializerMethodField()

    class Meta:
        model = IntegrationToken
        fields = ["id", "token", "prefix", "scopes", "expires_at", "revoked_at", "grace_until", "last_used_at"]
        fields += ["created_at", "active"]
        read_only_fields = fields

    def get_active(self, obj) -> bool:
        return obj.is_active(timezone.now())


class IntegrationSerializer(serializers.ModelSerializer):
    active_tokens = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Integration
        fields = ["id", "name", "kind", "callback_url", "require_signature", "is_active", "created_at"]
        fields += ["updated_at", "active_tokens"]
        read_only_fields = ["id", "created_at", "updated_at", "active_tokens"]

    def validate_callback_url(self, value):
        if value and (problem := ingest.valid_callback_url(value)):
            raise serializers.ValidationError(problem)
        return value


class IssueTokenSerializer(serializers.Serializer):
    scopes = serializers.ListField(child=serializers.ChoiceField(choices=IntegrationToken.SCOPES), min_length=1)
    expires_at = serializers.DateTimeField(required=False, allow_null=True)


ISSUED = inline_serializer(
    "IssuedToken",
    {"token": serializers.CharField(help_text="Solo se muestra una vez."), "record": TokenSerializer()},
)
SECRET = inline_serializer(
    "SigningSecret", {"signing_secret": serializers.CharField(help_text="Solo se muestra una vez.")}
)


# ============================================================ integraciones
class IntegrationListView(generics.ListCreateAPIView):
    permission_classes = [IsSupervisor]
    serializer_class = IntegrationSerializer
    pagination_class = V1CursorPagination

    def get_queryset(self):
        return Integration.objects.annotate(
            active_tokens=Count("tokens", filter=Q(tokens__revoked_at__isnull=True), distinct=True)
        )

    @extend_schema(tags=["integraciones"], responses={201: IntegrationSerializer})
    def post(self, request, *args, **kwargs):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        secret = secrets.token_urlsafe(32)
        integration = ser.save(signing_secret=secret, created_by=_agent(request))
        audit.info(
            "integración creada",
            extra={"integration_id": integration.id, "agent_id": getattr(_agent(request), "id", None)},
        )
        body = IntegrationSerializer(integration).data | {"signing_secret": secret}
        return Response(body, status=status.HTTP_201_CREATED)


class IntegrationDetailView(generics.RetrieveUpdateAPIView):
    permission_classes = [IsSupervisor]
    serializer_class = IntegrationSerializer
    queryset = Integration.objects.all()
    http_method_names = ["get", "patch"]

    def perform_update(self, serializer):
        integration = serializer.save()
        audit.info(
            "integración editada",
            extra={"integration_id": integration.id, "agent_id": getattr(_agent(self.request), "id", None)},
        )


class SigningSecretView(APIView):
    permission_classes = [IsSupervisor]

    @extend_schema(tags=["integraciones"], request=None, responses={200: SECRET})
    def post(self, request, pk: int):
        integration = get_object_or_404(Integration, pk=pk)
        integration.signing_secret = secrets.token_urlsafe(32)
        integration.save(update_fields=["signing_secret", "updated_at"])
        audit.info(
            "secreto de firma rotado", extra={"integration_id": pk, "agent_id": getattr(_agent(request), "id", None)}
        )
        return Response({"signing_secret": integration.signing_secret})


# ============================================================ tokens
class TokenListView(APIView):
    permission_classes = [IsSupervisor]

    @extend_schema(tags=["integraciones"], responses=TokenSerializer(many=True))
    def get(self, request, pk: int):
        integration = get_object_or_404(Integration, pk=pk)
        return Response(TokenSerializer(integration.tokens.order_by("-id")[:200], many=True).data)

    @extend_schema(tags=["integraciones"], request=IssueTokenSerializer, responses={201: ISSUED})
    def post(self, request, pk: int):
        integration = get_object_or_404(Integration, pk=pk)
        ser = IssueTokenSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            issued = tokens.issue_token(
                integration,
                scopes=ser.validated_data["scopes"],
                expires_at=ser.validated_data.get("expires_at"),
                by=_agent(request),
            )
        except tokens.TokenError as exc:
            raise ApiError(exc.code, exc.message, http_status=400) from exc
        return Response({"token": issued.token, "record": TokenSerializer(issued.record).data}, status=201)


class _TokenAction(APIView):
    permission_classes = [IsSupervisor]

    def _token(self, pk: int, token_id: int) -> IntegrationToken:
        return get_object_or_404(IntegrationToken.objects.select_related("integration"), pk=token_id, integration_id=pk)


class TokenRevokeView(_TokenAction):
    @extend_schema(tags=["integraciones"], request=None, responses=TokenSerializer)
    def post(self, request, pk: int, token_id: int):
        token = tokens.revoke_token(self._token(pk, token_id), by=_agent(request))
        return Response(TokenSerializer(token).data)


class TokenRotateView(_TokenAction):
    @extend_schema(tags=["integraciones"], request=None, responses={201: ISSUED})
    def post(self, request, pk: int, token_id: int):
        try:
            issued = tokens.rotate_token(self._token(pk, token_id), by=_agent(request))
        except tokens.TokenError as exc:
            raise ApiError(exc.code, exc.message, http_status=400) from exc
        return Response({"token": issued.token, "record": TokenSerializer(issued.record).data}, status=201)


# ============================================================ webhook
ACCEPTED = inline_serializer(
    "InboundAccepted",
    {"request_id": serializers.UUIDField(), "status": serializers.CharField(), "status_url": serializers.CharField()},
)
REQUEST_STATUS = inline_serializer(
    "InboundStatus",
    {
        "request_id": serializers.UUIDField(),
        "type": serializers.CharField(),
        "status": serializers.CharField(),
        "result": serializers.JSONField(),
        "error_code": serializers.CharField(allow_null=True),
        "received_at": serializers.DateTimeField(),
        "finished_at": serializers.DateTimeField(allow_null=True),
        "callback_status": serializers.CharField(),
    },
)
ENVELOPE = inline_serializer(
    "InboundEnvelope",
    {
        "type": serializers.ChoiceField(
            choices=["contract.validate", "contract.execute", "conversation.open", "note.create", "alert.raise"]
        ),
        "data": serializers.JSONField(),
        "callback_url": serializers.URLField(required=False),
    },
)


class _HookView(APIView):
    authentication_classes = [IntegrationTokenAuthentication]
    permission_classes = [HasScope]


class InboundHookView(_HookView):
    """BR-WH: orden fijo del más barato al más caro. Sin llamadas externas (NFR-A1-02)."""

    required_scope = "hooks:write"

    @extend_schema(
        tags=["webhook"],
        request=ENVELOPE,
        parameters=[
            OpenApiParameter("Idempotency-Key", str, OpenApiParameter.HEADER, required=True),
            OpenApiParameter("X-WS-Timestamp", str, OpenApiParameter.HEADER),
            OpenApiParameter("X-WS-Signature", str, OpenApiParameter.HEADER, description="sha256=<hex>"),
        ],
        responses={202: ACCEPTED, 200: ACCEPTED},
    )
    def post(self, request):
        t0 = time.perf_counter()
        token = integration_token(request)
        integration = token.integration
        try:
            check_rate(token)  # 429
            ingest.check_capacity()  # 503
            body = ingest.read_body(request)  # 413
            ingest.check_signature(integration, request.headers, body)  # 401
            key = ingest.idempotency_key(request.headers)  # 400
            envelope = ingest.parse_envelope(body)  # 422
            ingest.check_type_scope(token, envelope)  # 403 por tipo
            req, created = ingest.accept(integration, key=key, envelope=envelope, token_prefix=token.prefix)  # 409
        except ApiError:
            metrics.incr("ingest.rejected")
            raise
        metrics.incr("ingest.accepted" if created else "ingest.duplicate")
        metrics.observe_latency("ingest", (time.perf_counter() - t0) * 1000)  # NFR-R1: solo la aceptación
        if created:
            ingest.schedule(req.id)
        body = {
            "request_id": str(req.public_id),
            "status": req.status,
            "status_url": reverse("v1-hook-request", args=[req.public_id]),
        }
        return Response(body, status=status.HTTP_202_ACCEPTED if created else status.HTTP_200_OK)


class InboundStatusView(_HookView):
    required_scope = "requests:read"

    @extend_schema(tags=["webhook"], responses={200: REQUEST_STATUS, 404: OpenApiResponse(description="No existe")})
    def get(self, request, request_id):
        token = integration_token(request)
        req = InboundRequest.objects.filter(public_id=request_id, integration_id=token.integration_id).first()
        if req is None:  # BR-WH-12: de otra integración → 404, no 403
            raise ApiError("not_found", "El pedido no existe.", http_status=404)
        return Response(req.as_public())


# ============================================================ operación
OPS_COUNTERS = ("ingest.accepted", "ingest.duplicate", "ingest.rejected")


class OpsMetricsView(APIView):
    permission_classes = [IsAgent]

    @extend_schema(tags=["operación"], responses=inline_serializer("OpsMetrics", {"metrics": serializers.JSONField()}))
    def get(self, request):
        snap = metrics.snapshot(OPS_COUNTERS, ("ingest",))
        snap["ingest_pending"] = ingest.pending_count()
        return Response({"metrics": snap})
