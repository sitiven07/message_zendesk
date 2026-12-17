"""Ajustes del esquema OpenAPI (drf-spectacular)."""

from __future__ import annotations

V1_PREFIX = "/api/v1/"


def only_v1(endpoints, **kwargs):
    """El contrato publicado es la API v1 (FR-12); la API legada no se documenta ni se toca (P10)."""
    return [endpoint for endpoint in endpoints if endpoint[0].startswith(V1_PREFIX)]
