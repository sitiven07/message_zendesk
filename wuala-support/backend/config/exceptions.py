"""Manejador global de errores de DRF (SECURITY-09 / SECURITY-15)."""

import logging

from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

log = logging.getLogger("apps")
security = logging.getLogger("security")


def exception_handler(exc, context):
    response = drf_exception_handler(exc, context)
    request = context.get("request")
    path = getattr(request, "path", "?")
    if response is None:
        # Error no controlado: se registra completo y se responde genérico (fail closed).
        log.exception("Error no controlado en %s", path)
        return Response({"detail": "Error interno"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
    if response.status_code in (401, 403, 429):
        user = getattr(request, "user", None)
        security.warning(
            "acceso rechazado",
            extra={
                "event": "http_denied",
                "status": response.status_code,
                "path": path,
                "user_id": getattr(user, "pk", None),
                "ip": request.META.get("REMOTE_ADDR") if request else None,
            },
        )
    return response
