"""
Página del iframe del widget (BR-WG-05, SEC-A1-04).

Se genera aquí para poder enviar `Content-Security-Policy: frame-ancestors <orígenes
publicados>` (no existe en <meta>), pero se publica a través del origen del widget: nginx
(compose) o el proxy de Vite (dev) reenvían /embed/ al backend. Así sus activos (/assets o el
entry de Vite) y la API (/api, /ws) son del mismo origen que la página.
"""

from __future__ import annotations

import secrets

from django.conf import settings
from django.shortcuts import render
from django.views.decorators.clickjacking import xframe_options_exempt
from django.views.decorators.http import require_GET

from . import services


def _csp(entry, *, preview: bool, nonce: str) -> str:
    dev = settings.WIDGET_DEV_SERVER
    script = f"script-src 'self' 'nonce-{nonce}'"
    style = "style-src 'self' 'unsafe-inline'" if dev else "style-src 'self'"
    return "; ".join(
        [
            "default-src 'self'",
            script,
            style,
            "img-src 'self' data: https:" + (" http:" if settings.IS_LOCAL else ""),
            "connect-src 'self'",
            "font-src 'self'",
            "object-src 'none'",
            "base-uri 'none'",
            "form-action 'self'",
            services.frame_ancestors(entry, preview=preview),
        ]
    )


@require_GET
@xframe_options_exempt  # el control de incrustación lo hace frame-ancestors (CSP)
def frame(request, key: str):
    entry = services.lookup(key)
    preview = request.GET.get("preview") == "1"
    nonce = secrets.token_urlsafe(16)
    if entry is None:
        response = render(request, "widgets/not_found.html", status=404)
        response["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        return response
    boot = {
        "key": entry["key"],
        "version": entry["version"],
        "config": entry["public"],
        "origins": entry["origins"],  # ya son públicos: van en frame-ancestors
        "preview": preview,
        "console_origin": settings.CONSOLE_ORIGIN if preview else "",
    }
    response = render(
        request,
        "widgets/frame.html",
        {"boot": boot, "dev": settings.WIDGET_DEV_SERVER, "nonce": nonce, "title": entry["public"]["texts"]["title"]},
    )
    response["Content-Security-Policy"] = _csp(entry, preview=preview, nonce=nonce)
    response["Cache-Control"] = "no-store"
    response["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response
