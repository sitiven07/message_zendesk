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
    WidgetSessionSerializer,
    conversation_dict,
    event_dict,
    message_dict,
)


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
    resume = s.validated_data.get("resume_token")
    if resume:
        conv_id = read_widget_token(resume)
        if conv_id and Conversation.objects.filter(pk=conv_id).exclude(status=Conversation.Status.CLOSED).exists():
            return Response({"token": resume, "conversation_id": conv_id, "resumed": True})
    data = {k: v for k, v in s.validated_data.items() if k != "resume_token"}
    conv = services.open_conversation(**data)
    return Response(
        {"token": make_widget_token(conv.id), "conversation_id": conv.id, "resumed": False},
        status=status.HTTP_201_CREATED,
    )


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
