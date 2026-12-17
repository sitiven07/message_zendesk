"""
API v1 de contratos (C-05, FR-03). Doble autenticación: JWT de agente o token de
integración con scope (`contracts:validate` / `contracts:execute`).

- GET  /contracts/                      catálogo (caché 60 s + ETag/304)
- POST /contracts/                      publicar versión (supervisor; valida la definición)
- GET  /contracts/{key}/                definición habilitada
- POST /contracts/{key}/disable         deshabilitar (supervisor)
- POST /contracts/{key}/validate        presupuesto 5 s → 200 o 202 pending
- POST /contracts/{key}/execute         Idempotency-Key obligatoria
- GET  /contracts/validations/{id}/     consultar una validación
"""

from __future__ import annotations

import json
import logging

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from apps.accounts.permissions import IsSupervisor
from apps.integrations.auth import HasScope, IntegrationTokenAuthentication, integration_token
from apps.integrations.ingest import IDEMPOTENCY_RE
from apps.integrations.openapi import _cached_spec
from config.api_errors import ApiError
from config.cache import cached, etag_for, invalidate

from . import services
from .models import Contract, ContractValidation
from .schema import validate_definition

audit = logging.getLogger("audit")
CATALOG_KEY = "contracts:catalog"
CATALOG_TTL_S = 60
DUAL_AUTH = [IntegrationTokenAuthentication, JWTAuthentication]


class ContractSerializer(serializers.ModelSerializer):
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
        read_only_fields = ["version", "enabled"]
        validators = []  # la versión la asigna la publicación (unicidad garantizada en la transacción)


class InputSerializer(serializers.Serializer):
    input = serializers.JSONField()
    conversation_id = serializers.IntegerField(required=False, min_value=1)

    def validate_input(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Debe ser un objeto.")
        return value


RESULT = inline_serializer(
    "ContractResult",
    {
        "validation_id": serializers.UUIDField(),
        "contract": serializers.CharField(),
        "version": serializers.IntegerField(),
        "status": serializers.ChoiceField(choices=ContractValidation.Status.choices),
        "violations": serializers.JSONField(),
        "error_code": serializers.CharField(allow_null=True),
        "facts_summary": serializers.JSONField(),
        "duration_ms": serializers.IntegerField(),
        "execution": serializers.ChoiceField(choices=ContractValidation.Execution.choices),
    },
)


def _agent(request):
    return getattr(request.user, "agent", None)


def _contract_or_404(key: str) -> Contract:
    try:
        return services.get_contract(key)
    except services.ContractNotFound as exc:
        raise ApiError("contract_not_found", "El contrato no existe o no está habilitado.", http_status=404) from exc


def _catalog_payload() -> tuple[bytes, str]:
    def compute():
        body = json.dumps({"results": services.catalog()}, separators=(",", ":"), ensure_ascii=False)
        return body, etag_for(body)

    return cached(CATALOG_KEY, CATALOG_TTL_S, compute)


class ContractListView(APIView):
    authentication_classes = DUAL_AUTH
    required_scope = "contracts:validate"
    allow_agents = True

    def get_permissions(self):
        return [IsSupervisor()] if self.request.method == "POST" else [HasScope()]

    @extend_schema(
        tags=["contratos"],
        operation_id="contracts_catalog",
        responses=inline_serializer("Catalog", {"results": serializers.JSONField()}),
    )
    def get(self, request):
        body, etag = _catalog_payload()
        if request.headers.get("If-None-Match") == etag:
            return Response(status=status.HTTP_304_NOT_MODIFIED, headers={"ETag": etag})
        return Response(json.loads(body), headers={"ETag": etag, "Cache-Control": "private, max-age=0"})

    @extend_schema(tags=["contratos"], request=ContractSerializer, responses={201: ContractSerializer})
    def post(self, request):
        """Publica una versión nueva: la anterior se deshabilita en la misma transacción."""
        ser = ContractSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        candidate = Contract(**ser.validated_data)
        try:
            validate_definition(candidate, _cached_spec())
        except ValidationError as exc:
            raise ApiError(
                "invalid_definition", "La definición no es válida.", http_status=400, details={"errors": exc.messages}
            ) from exc
        with transaction.atomic():
            current = Contract.objects.select_for_update().filter(key=candidate.key)
            last = current.aggregate(v=Max("version"))["v"] or 0
            current.filter(enabled=True).update(enabled=False)
            candidate.version = last + 1
            candidate.enabled = True
            candidate.created_by = _agent(request)
            candidate.save()
        invalidate(CATALOG_KEY)
        audit.info(
            "contrato publicado", extra={"contract": str(candidate), "agent_id": getattr(_agent(request), "id", None)}
        )
        return Response(ContractSerializer(candidate).data, status=status.HTTP_201_CREATED)


class ContractDetailView(APIView):
    authentication_classes = DUAL_AUTH
    permission_classes = [HasScope]
    required_scope = "contracts:validate"
    allow_agents = True

    @extend_schema(tags=["contratos"], responses=ContractSerializer)
    def get(self, request, key: str):
        return Response(ContractSerializer(_contract_or_404(key)).data)


class ContractDisableView(APIView):
    permission_classes = [IsSupervisor]

    @extend_schema(tags=["contratos"], request=None, responses={204: None})
    def post(self, request, key: str):
        contract = _contract_or_404(key)
        Contract.objects.filter(pk=contract.pk).update(enabled=False)
        invalidate(CATALOG_KEY)
        audit.info(
            "contrato deshabilitado",
            extra={"contract": str(contract), "agent_id": getattr(_agent(request), "id", None)},
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


def _origin(request) -> str:
    return ContractValidation.Origin.WEBHOOK if integration_token(request) else ContractValidation.Origin.CONSOLE


class ContractValidateView(APIView):
    authentication_classes = DUAL_AUTH
    permission_classes = [HasScope]
    required_scope = "contracts:validate"
    allow_agents = True

    @extend_schema(tags=["contratos"], request=InputSerializer, responses={200: RESULT, 202: RESULT})
    def post(self, request, key: str):
        ser = InputSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        _contract_or_404(key)
        validation = services.validate(
            key, ser.validated_data["input"], origin=_origin(request), by=_agent(request), budget_s=services.budget()
        )
        pending = validation.status == ContractValidation.Status.PENDING
        return Response(validation.as_result(), status=status.HTTP_202_ACCEPTED if pending else status.HTTP_200_OK)


class ContractExecuteView(APIView):
    authentication_classes = DUAL_AUTH
    permission_classes = [HasScope]
    required_scope = "contracts:execute"
    allow_agents = True

    @extend_schema(
        tags=["contratos"],
        request=InputSerializer,
        parameters=[OpenApiParameter("Idempotency-Key", str, OpenApiParameter.HEADER, required=True)],
        responses={200: RESULT},
    )
    def post(self, request, key: str):
        idem = (request.headers.get("Idempotency-Key") or "").strip()
        if not IDEMPOTENCY_RE.match(idem):
            raise ApiError("idempotency_key_required", "Cabecera Idempotency-Key obligatoria.", http_status=400)
        ser = InputSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        _contract_or_404(key)
        token = integration_token(request)
        scope = f"tk:{token.integration_id}" if token else f"ag:{request.user.pk}"
        try:
            validation = services.execute(
                key,
                ser.validated_data["input"],
                idempotency_key=f"api:{scope}:{idem}"[:120],
                origin=_origin(request),
                conversation_id=ser.validated_data.get("conversation_id"),
                by=_agent(request),
            )
        except services.conversations.ServiceError as exc:
            raise ApiError("not_found", "La conversación no existe.", http_status=404) from exc
        if validation.contract.key != key:
            raise ApiError("idempotency_conflict", "La Idempotency-Key ya se usó con otro contrato.", http_status=409)
        return Response(validation.as_result())


class ValidationDetailView(APIView):
    authentication_classes = DUAL_AUTH
    permission_classes = [HasScope]
    required_scope = "contracts:validate"
    allow_agents = True

    @extend_schema(tags=["contratos"], responses=RESULT)
    def get(self, request, validation_id):
        qs = ContractValidation.objects.select_related("contract", "inbound_request")
        validation = qs.filter(public_id=validation_id).first()
        token = integration_token(request)
        owner = validation and validation.inbound_request and validation.inbound_request.integration_id
        if validation is None or (token and owner != token.integration_id):
            raise ApiError("not_found", "La validación no existe.", http_status=404)
        return Response(validation.as_result())
