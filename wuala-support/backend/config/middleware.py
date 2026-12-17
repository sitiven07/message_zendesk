"""Middlewares transversales: correlación (request_id) y cabeceras de seguridad (SECURITY-04)."""

import re

from django.conf import settings

from .logging import reset_request_id, set_request_id

_VALID_RID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")


class RequestIdMiddleware:
    """Toma `X-Request-ID` entrante (si es válido) o genera uno; lo devuelve en la respuesta."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.headers.get("X-Request-ID", "")
        token = set_request_id(incoming if _VALID_RID.match(incoming) else None)
        try:
            from .logging import get_request_id

            request.request_id = get_request_id()
            response = self.get_response(request)
            response["X-Request-ID"] = request.request_id
            return response
        finally:
            reset_request_id(token)


class SecurityHeadersMiddleware:
    """CSP y Referrer-Policy en todas las respuestas (nosniff/X-Frame los pone Django)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        csp = (
            settings.CONTENT_SECURITY_POLICY_ADMIN
            if request.path.startswith("/admin/")
            else settings.CONTENT_SECURITY_POLICY
        )
        response.setdefault("Content-Security-Policy", csp)
        response.setdefault("Referrer-Policy", settings.SECURE_REFERRER_POLICY)
        response.setdefault("X-Content-Type-Options", "nosniff")
        return response
