"""API v1 — Gestión de tickets de soporte."""

from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsAgent

from .models import Ticket, TicketNote


class TicketSerializer(serializers.ModelSerializer):
    assigned_to_name = serializers.SerializerMethodField()
    created_by_name = serializers.SerializerMethodField()
    priority_label = serializers.SerializerMethodField()
    status_label = serializers.SerializerMethodField()

    class Meta:
        model = Ticket
        fields = [
            "id", "title", "description", "status", "status_label",
            "priority", "priority_label",
            "conversation_id", "assigned_to", "assigned_to_name",
            "created_by", "created_by_name",
            "created_at", "updated_at", "resolved_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at", "created_by", "resolved_at"]

    def get_assigned_to_name(self, obj):
        return obj.assigned_to.display_name if obj.assigned_to_id else None

    def get_created_by_name(self, obj):
        return obj.created_by.display_name if obj.created_by_id else None

    def get_priority_label(self, obj):
        return obj.get_priority_display()

    def get_status_label(self, obj):
        return obj.get_status_display()


class TicketNoteSerializer(serializers.ModelSerializer):
    author_name = serializers.SerializerMethodField()

    class Meta:
        model = TicketNote
        fields = ["id", "body", "is_internal", "author", "author_name", "created_at"]
        read_only_fields = ["id", "author", "created_at"]

    def get_author_name(self, obj):
        return obj.author.display_name if obj.author_id else None


class TicketListView(APIView):
    permission_classes = [IsAgent]

    def get(self, request):
        qs = Ticket.objects.select_related("assigned_to__user", "created_by__user", "conversation__customer")
        status_filter = request.query_params.get("status")
        if status_filter:
            qs = qs.filter(status=status_filter)
        # Operadores solo ven sus propios tickets asignados.
        agent = getattr(request.user, "agent", None)
        if agent and not (request.user.is_staff or agent.is_supervisor):
            qs = qs.filter(assigned_to=agent)
        return Response(TicketSerializer(qs, many=True).data)

    def post(self, request):
        ser = TicketSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        agent = getattr(request.user, "agent", None)
        ser.save(created_by=agent)
        return Response(ser.data, status=status.HTTP_201_CREATED)


class TicketDetailView(APIView):
    permission_classes = [IsAgent]

    def _get(self, pk):
        try:
            return Ticket.objects.select_related("assigned_to__user", "created_by__user").get(pk=pk)
        except Ticket.DoesNotExist:
            return None

    def get(self, request, pk: int):
        ticket = self._get(pk)
        if not ticket:
            return Response({"error": {"code": "not_found", "message": "Ticket no existe"}}, status=404)
        return Response(TicketSerializer(ticket).data)

    def patch(self, request, pk: int):
        ticket = self._get(pk)
        if not ticket:
            return Response({"error": {"code": "not_found", "message": "Ticket no existe"}}, status=404)
        ser = TicketSerializer(ticket, data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        new_status = request.data.get("status")
        if new_status == Ticket.Status.RESOLVED and not ticket.resolved_at:
            ser.save(resolved_at=timezone.now())
        elif new_status and new_status != Ticket.Status.RESOLVED:
            ser.save(resolved_at=None)
        else:
            ser.save()
        return Response(TicketSerializer(self._get(pk)).data)


class TicketNotesView(APIView):
    permission_classes = [IsAgent]

    def get(self, request, pk: int):
        notes = TicketNote.objects.filter(ticket_id=pk).select_related("author__user")
        return Response(TicketNoteSerializer(notes, many=True).data)

    def post(self, request, pk: int):
        try:
            ticket = Ticket.objects.get(pk=pk)
        except Ticket.DoesNotExist:
            return Response({"error": {"code": "not_found", "message": "Ticket no existe"}}, status=404)
        ser = TicketNoteSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        agent = getattr(request.user, "agent", None)
        ser.save(ticket=ticket, author=agent)
        return Response(ser.data, status=status.HTTP_201_CREATED)
