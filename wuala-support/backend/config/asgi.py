"""
ASGI: HTTP lo atiende Django; WebSocket lo atiende Channels.

  ws/chat/?token=<widget_token>   -> cliente (widget)
  ws/agent/?token=<jwt_access>    -> agentes (panel)
"""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django_asgi_app = get_asgi_application()

from channels.routing import ProtocolTypeRouter, URLRouter  # noqa: E402
from channels.security.websocket import AllowedHostsOriginValidator  # noqa: E402

from apps.accounts.ws_auth import QueryTokenAuthMiddleware  # noqa: E402
from apps.conversations.routing import websocket_urlpatterns  # noqa: E402

application = ProtocolTypeRouter(
    {
        "http": django_asgi_app,
        "websocket": AllowedHostsOriginValidator(QueryTokenAuthMiddleware(URLRouter(websocket_urlpatterns))),
    }
)
