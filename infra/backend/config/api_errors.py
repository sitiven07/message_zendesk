"""
Errores de la API v1 (NFR-S26, DJ-API): envelope único y catálogo cerrado.

    {"error": {"code": "<código>", "message": "<texto>", "details": {...}}}

Solo aplica bajo `/api/v1/`; la API existente conserva su formato (P10).
"""

from __future__ import annotations

from rest_framework import exceptions, status

V1_PREFIX = "/api/v1/"


class ApiError(exceptions.APIException):
    """Error de negocio con código del catálogo (business-rules.md → catálogo de errores)."""

    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "bad_request"

    def __init__(self, code: str, message: str, *, http_status: int | None = None, details=None, headers=None):
        super().__init__(detail=message, code=code)
        self.code = code
        self.message = message
        self.details = details
        self.extra_headers = headers or {}
        if http_status is not None:
            self.status_code = http_status


# Códigos por defecto para excepciones estándar de DRF.
_DEFAULT_CODES: dict[type[exceptions.APIException], tuple[int, str]] = {
    exceptions.ValidationError: (status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid_input"),
    exceptions.ParseError: (status.HTTP_400_BAD_REQUEST, "malformed_request"),
    exceptions.NotAuthenticated: (status.HTTP_401_UNAUTHORIZED, "not_authenticated"),
    exceptions.AuthenticationFailed: (status.HTTP_401_UNAUTHORIZED, "invalid_token"),
    exceptions.PermissionDenied: (status.HTTP_403_FORBIDDEN, "forbidden"),
    exceptions.NotFound: (status.HTTP_404_NOT_FOUND, "not_found"),
    exceptions.MethodNotAllowed: (status.HTTP_405_METHOD_NOT_ALLOWED, "method_not_allowed"),
    exceptions.UnsupportedMediaType: (status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "unsupported_media_type"),
    exceptions.Throttled: (status.HTTP_429_TOO_MANY_REQUESTS, "rate_limited"),
}

_MESSAGES = {
    "invalid_input": "Los datos enviados no son válidos.",
    "not_found": "El recurso no existe.",
    "rate_limited": "Demasiadas solicitudes; reintente más tarde.",
}


def envelope(code: str, message: str, details=None) -> dict:
    body: dict = {"code": code, "message": message}
    if details is not None:
        body["details"] = details
    return {"error": body}


def to_v1(exc: exceptions.APIException, response) -> None:
    """Reescribe una respuesta de error de DRF al envelope v1 (en el sitio)."""
    if isinstance(exc, ApiError):
        response.status_code = exc.status_code
        response.data = envelope(exc.code, exc.message, exc.details)
        for name, value in exc.extra_headers.items():
            response[name] = value
        return
    http_status, code = response.status_code, "error"
    for cls, (default_status, default_code) in _DEFAULT_CODES.items():
        if isinstance(exc, cls):
            http_status, code = default_status, default_code
            break
    details = None
    if isinstance(exc, exceptions.ValidationError):
        details = response.data
        message = _MESSAGES["invalid_input"]
    else:
        detail = response.data.get("detail") if isinstance(response.data, dict) else None
        message = str(detail) if detail else _MESSAGES.get(code, "Error.")
    response.status_code = http_status
    response.data = envelope(code, message, details)
