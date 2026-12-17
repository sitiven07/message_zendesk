import logging

from rest_framework.decorators import api_view
from rest_framework.response import Response
from rest_framework_simplejwt.views import TokenObtainPairView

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
                {"id": agent.id, "level": agent.level, "status": agent.status, "is_supervisor": agent.is_supervisor}
                if agent
                else None
            ),
        }
    )
