import logging

from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from .models import Agent
from .permissions import IsAgent, IsSupervisor
from .throttles import LoginIPThrottle, LoginUserThrottle

security = logging.getLogger("security")


class ThrottledTokenObtainPairView(TokenObtainPairView):
    """Login JWT con throttle por IP y por usuario; registra los fallos sin la contraseña."""

    throttle_classes = [LoginIPThrottle, LoginUserThrottle]

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        if response.status_code == 401:
            security.warning(
                "login fallido",
                extra={
                    "event": "login_failed",
                    "username": str(request.data.get("username", ""))[:150],
                    "ip": request.META.get("REMOTE_ADDR"),
                },
            )
        return response


@api_view(["GET"])
def me(request):
    agent = getattr(request.user, "agent", None)
    return Response(
        {
            "username": request.user.get_username(),
            "name": request.user.get_full_name() or request.user.get_username(),
            "agent": (
                {
                    "id": agent.id,
                    "level": agent.level,
                    "status": agent.status,
                    "is_supervisor": agent.is_supervisor,
                    "role": agent.role,
                }
                if agent
                else None
            ),
        }
    )


class AgentListView(APIView):
    """Lista todos los agentes (admin) o solo el propio (operator)."""

    permission_classes = [IsAgent]

    def get(self, request):
        agents = Agent.objects.select_related("user").all()
        return Response(
            [
                {
                    "id": a.id,
                    "name": a.display_name,
                    "username": a.user.get_username(),
                    "status": a.status,
                    "level": a.level,
                    "role": a.role,
                    "is_supervisor": a.is_supervisor,
                }
                for a in agents
            ]
        )


class AgentRoleView(APIView):
    """Actualiza el rol de un agente — solo supervisores/admin."""

    permission_classes = [IsSupervisor]

    def patch(self, request, pk: int):
        try:
            agent = Agent.objects.select_related("user").get(pk=pk)
        except Agent.DoesNotExist:
            return Response({"error": {"code": "not_found", "message": "Agente no existe"}}, status=404)
        new_role = request.data.get("role")
        if new_role not in (Agent.Role.ADMIN, Agent.Role.OPERATOR):
            return Response(
                {"error": {"code": "invalid_role", "message": "role debe ser 'admin' u 'operator'"}},
                status=400,
            )
        agent.role = new_role
        # Admin → siempre supervisor; operator → quitar supervisor solo si no es staff
        if new_role == Agent.Role.ADMIN:
            agent.is_supervisor = True
        elif not request.user.is_staff:
            agent.is_supervisor = False
        agent.save(update_fields=["role", "is_supervisor"])
        return Response({"id": agent.id, "role": agent.role, "is_supervisor": agent.is_supervisor})
