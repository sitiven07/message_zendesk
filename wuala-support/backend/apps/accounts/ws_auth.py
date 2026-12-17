"""
Autenticación de WebSocket por token en query string (?token=...).

- /ws/chat/  → token firmado del widget  → scope["widget_conversation_id"]
- /ws/agent/ → JWT de acceso (SimpleJWT) → scope["user"]
Los navegadores no permiten cabeceras personalizadas en WebSocket, por eso
el token viaja en la URL (usar siempre wss:// en producción).
"""

from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.core import signing

WIDGET_SALT = "support.widget"


def make_widget_token(conversation_id: int) -> str:
    return signing.dumps({"c": conversation_id}, salt=WIDGET_SALT)


def read_widget_token(token: str):
    try:
        data = signing.loads(token, salt=WIDGET_SALT, max_age=settings.SUPPORT["WIDGET_TOKEN_MAX_AGE"])
        return int(data["c"])
    except (signing.BadSignature, KeyError, TypeError, ValueError):
        return None


@database_sync_to_async
def _user_from_jwt(token: str):
    from rest_framework_simplejwt.exceptions import TokenError
    from rest_framework_simplejwt.tokens import AccessToken

    try:
        payload = AccessToken(token)
        return get_user_model().objects.select_related("agent__user").get(pk=payload["user_id"], is_active=True)
    except (TokenError, KeyError, get_user_model().DoesNotExist):
        return AnonymousUser()


class QueryTokenAuthMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        scope = dict(scope)
        token = (parse_qs(scope.get("query_string", b"").decode()).get("token") or [""])[0]
        scope["user"] = AnonymousUser()
        scope["widget_conversation_id"] = None
        path = scope.get("path", "")
        if token and path.startswith("/ws/agent"):
            scope["user"] = await _user_from_jwt(token)
        elif token and path.startswith("/ws/chat"):
            scope["widget_conversation_id"] = read_widget_token(token)
        return await self.app(scope, receive, send)
