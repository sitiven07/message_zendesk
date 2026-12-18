import logging

import httpx
from django.conf import settings
from django.db.models import Avg, Count, F, Q
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, BasePermission
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from apps.accounts.models import Agent
from apps.accounts.ws_auth import make_widget_token, read_widget_token

from . import services
from .models import CannedResponse, Conversation, Message
from .serializers import (
    CannedResponseSerializer,
    IdentifySerializer,
    WidgetSessionSerializer,
    conversation_dict,
    event_dict,
    message_dict,
)

security = logging.getLogger("security")


def _int_param(request, name: str, default: int | None, *, minimum: int = 1, maximum: int | None = None):
    raw = request.query_params.get(name)
    if raw in (None, ""):
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ValidationError({name: "Debe ser un número entero."}) from None
    if value < minimum or (maximum is not None and value > maximum):
        rango = f"entre {minimum} y {maximum}" if maximum is not None else f">= {minimum}"
        raise ValidationError({name: f"Debe estar {rango}."})
    return value


class IsAgent(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and hasattr(request.user, "agent"))


class WidgetThrottle(AnonRateThrottle):
    def get_rate(self):
        return settings.SUPPORT["WIDGET_SESSION_RATE"]


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([WidgetThrottle])
def widget_session(request):
    """Inicia (o reanuda) la conversación del widget y devuelve el token del WebSocket."""
    s = WidgetSessionSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    widget_key = s.validated_data.get("widget_key") or ""
    extra = _widget_extra(request, widget_key, s.validated_data.get("host_origin") or "") if widget_key else {}
    resume = s.validated_data.get("resume_token")
    if resume:
        conv_id = read_widget_token(resume)
        if conv_id and Conversation.objects.filter(pk=conv_id).exclude(status=Conversation.Status.CLOSED).exists():
            return Response({"token": resume, "conversation_id": conv_id, "resumed": True})
    data = {k: v for k, v in s.validated_data.items() if k not in ("resume_token", "widget_key", "host_origin")}
    conv = services.open_conversation(**data, **extra)
    return Response(
        {"token": make_widget_token(conv.id), "conversation_id": conv.id, "resumed": False},
        status=status.HTTP_201_CREATED,
    )


def _widget_extra(request, widget_key: str, host_origin: str) -> dict:
    """
    BR-WG-06 (ajuste 2 del plan): con clave, el `Origin` debe ser el del widget y la página
    anfitriona (`host_origin`, informada por el iframe) uno de los orígenes publicados.
    La barrera fuerte es frame-ancestors (navegador); esto es defensa adicional.
    """
    from apps.widgets import services as widgets

    entry = widgets.lookup(widget_key)
    if entry is None:
        return _deny(404, "widget_not_found", "El widget no existe o no está publicado.")
    if not widgets.widget_origin_ok(request.headers.get("Origin", "")) or not widgets.origin_allowed(
        entry, host_origin
    ):
        security.warning(
            "Sesión de widget rechazada por origen",
            extra={"event": "widget_origin_denied", "widget": widget_key, "host_origin": host_origin[:120]},
        )
        return _deny(403, "origin_not_allowed", "Este chat no está habilitado en este sitio.")
    from apps.omnichannel.models import Channel

    return {
        "channel": Channel.objects.get(pk=entry["channel_id"]),
        "context": {"origin": host_origin[:300], "widget_key": widget_key},
    }


def _deny(status_code: int, code: str, message: str):
    from rest_framework.exceptions import APIException

    exc = APIException(detail={"code": code, "detail": message})
    exc.status_code = status_code
    raise exc


@api_view(["PATCH"])
@permission_classes([AllowAny])
@throttle_classes([WidgetThrottle])
def widget_identify(request):
    """BR-WG-07: `WualaSupport.identify(...)` desde el iframe (token del widget). Datos no verificados."""
    s = IdentifySerializer(data=request.data)
    s.is_valid(raise_exception=True)
    conv_id = read_widget_token(s.validated_data["token"])
    if not conv_id or not Conversation.objects.filter(pk=conv_id).exclude(status=Conversation.Status.CLOSED).exists():
        return Response({"detail": "Sesión no válida."}, status=status.HTTP_403_FORBIDDEN)
    data = {k: s.validated_data.get(k, "") for k in ("name", "email", "external_id")}
    customer = services.update_customer_identity(conv_id, **data)
    return Response({"name": customer.name, "verified": False})


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([WidgetThrottle])
def anon_chat(request):
    """Chat anónimo con IA real — sin sesión ni widget key (usado por chat.html)."""
    text = (request.data.get("message") or "").strip()
    if not text:
        return Response({"error": "El campo 'message' es obligatorio."}, status=400)

    cfg = settings.AI
    if cfg["PROVIDER"] == "anthropic" and cfg["API_KEY"]:
        try:
            resp = httpx.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": cfg["API_KEY"],
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": cfg["MODEL"],
                    "max_tokens": 300,
                    "system": (
                        "Eres el asistente de soporte de Wuala / Ihungo Channel. "
                        "Responde en español, en tono cercano y profesional, en máximo 80 palabras. "
                        "Ayuda con preguntas de soporte, precios, pedidos, problemas técnicos y dudas generales. "
                        "Si necesitas información específica de un pedido, pide el número de pedido."
                    ),
                    "messages": [{"role": "user", "content": text}],
                },
                timeout=httpx.Timeout(cfg.get("TIMEOUT", 20)),
            )
            if resp.status_code == 200:
                reply = "".join(b.get("text", "") for b in resp.json().get("content", [])).strip()
                if reply:
                    return Response({"reply": reply})
            else:
                log.warning("anon_chat: Anthropic devolvió %s", resp.status_code)
        except Exception:  # noqa: BLE001
            log.exception("anon_chat: fallo al llamar a Anthropic")

    return Response({"reply": "Un momento, tenemos una dificultad técnica. Por favor inténtalo de nuevo en unos segundos."})


@api_view(["GET"])
@permission_classes([IsAgent])
def conversation_list(request):
    qs = Conversation.objects.select_related(*services.CONV_RELATED)
    st = request.query_params.get("status")
    if st:
        statuses = [x.strip() for x in st.split(",") if x.strip()]
        invalid = sorted(set(statuses) - set(Conversation.Status.values))
        if invalid:
            raise ValidationError({"status": f"Valores no válidos: {', '.join(invalid)}"})
        qs = qs.filter(status__in=statuses)
    if request.query_params.get("mine") == "1":
        qs = qs.filter(assigned_agent=request.user.agent)
    q = (request.query_params.get("q") or "").strip()[:100]
    if q:
        qs = qs.filter(
            Q(customer__name__icontains=q)
            | Q(customer__email__icontains=q)
            | Q(pk=int(q) if q.isdigit() and len(q) <= 9 else 0)
        )
    limit = _int_param(request, "limit", 50, maximum=200)
    return Response([conversation_dict(c) for c in qs.order_by("-last_message_at")[:limit]])


@api_view(["GET"])
@permission_classes([IsAgent])
def conversation_messages(request, pk):
    """Historial paginado hacia atrás: ?before=<id>&limit=50"""
    qs = Message.objects.filter(conversation_id=pk).select_related("agent__user")
    before = _int_param(request, "before", None)
    if before:
        qs = qs.filter(id__lt=before)
    limit = _int_param(request, "limit", 50, maximum=200)
    msgs = list(qs.order_by("-id")[:limit])
    return Response([message_dict(m) for m in reversed(msgs)])


@api_view(["GET"])
@permission_classes([IsAgent])
def conversation_events(request, pk):
    conv = services.get_conversation(pk)
    return Response([event_dict(e) for e in conv.events.all()])


class CannedResponseList(generics.ListAPIView):
    permission_classes = [IsAgent]
    serializer_class = CannedResponseSerializer
    queryset = CannedResponse.objects.order_by("title")
    pagination_class = None


@api_view(["GET"])
@permission_classes([IsAgent])
def agents(request):
    rows = Agent.objects.select_related("user").order_by("level", "user__username")
    return Response([{"id": a.id, "name": a.display_name, "status": a.status, "level": a.level} for a in rows])


@api_view(["GET"])
@permission_classes([IsAgent])
def stats(request):
    today = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    by_status = dict(Conversation.objects.values_list("status").annotate(n=Count("id")))
    today_qs = Conversation.objects.filter(created_at__gte=today)
    wait = (
        Conversation.objects.filter(assigned_at__gte=today, queued_at__isnull=False)
        .annotate(w=F("assigned_at") - F("queued_at"))
        .aggregate(avg=Avg("w"))["avg"]
    )
    resolved_today = today_qs.filter(status__in=["resolved", "closed"])
    return Response(
        {
            "by_status": by_status,
            "today": {
                "opened": today_qs.count(),
                "resolved": resolved_today.count(),
                "resolved_by_bot": resolved_today.filter(assigned_agent__isnull=True).count(),
                "escalated": today_qs.filter(queued_at__isnull=False).count(),
                "avg_wait_seconds": wait.total_seconds() if wait else None,
                "csat_avg": today_qs.aggregate(a=Avg("csat"))["a"],
            },
            "agents_online": Agent.objects.filter(status=Agent.Status.ONLINE).count(),
        }
    )
