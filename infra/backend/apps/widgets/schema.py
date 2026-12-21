"""
Validación de la configuración de un widget (BR-WG-01/02). Funciones puras (objetivo de PBT).

Personalización CERRADA: colores con contraste AA verificado, radio, fuente de una lista,
posición, icono de un set, textos planos y avatar https. Nada de CSS ni HTML libre.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
HOST_RE = re.compile(r"^(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)*$")
FORBIDDEN_TEXT = re.compile(r"[<>\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

AA = 4.5
DARK, LIGHT = "#0b1218", "#ffffff"
MAX_ORIGINS = 20
DEFAULT_PORTS = {"http": 80, "https": 443}

FONTS = {
    "system": "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif",
    "sans": "'Inter', 'Helvetica Neue', Arial, sans-serif",
    "serif": "Georgia, 'Times New Roman', serif",
    "rounded": "ui-rounded, 'Nunito', 'Segoe UI', system-ui, sans-serif",
}
POSITIONS = ("bottom-right", "bottom-left")
ICONS = ("chat", "help", "headset", "sparkles")

DEFAULT_THEME = {
    "primary": "#0d7a43",
    "background": "#ffffff",
    "text": "#17212b",
    "radius": 16,
    "font": "system",
    "position": "bottom-right",
    "launcher_icon": "chat",
}
DEFAULT_TEXTS = {
    "title": "Soporte Wuala",
    "greeting": "Respondemos en minutos",
    "launcher_label": "Abrir soporte",
}
TEXT_LIMITS = {"title": 40, "greeting": 160, "launcher_label": 24}
TOP_KEYS = {"theme", "texts", "avatar_url", "allowed_origins"}


# ------------------------------------------------------------------ contraste (WCAG 2.x)
def _channel(c: int) -> float:
    v = c / 255
    return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4


def luminance(hex_color: str) -> float:
    if not HEX_RE.match(hex_color or ""):
        raise ValueError(f"Color inválido: {hex_color!r}")
    r, g, b = (int(hex_color[i : i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast_ratio(a: str, b: str) -> float:
    """Relación de contraste en [1, 21], simétrica."""
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def on_color(primary: str) -> str:
    """Color del texto sobre `primary`: blanco o casi negro, el de mayor contraste."""
    return LIGHT if contrast_ratio(primary, LIGHT) >= contrast_ratio(primary, DARK) else DARK


# ------------------------------------------------------------------ orígenes (BR-WG-02)
def normalize_origin(raw: str, *, allow_http: bool = False, allow_wildcard: bool = True) -> str | None:
    """`scheme://host[:puerto]` en minúsculas, sin ruta ni credenciales; None si no es válido."""
    if not isinstance(raw, str) or not raw or len(raw) > 300 or raw.strip() != raw:
        return None
    try:
        parts = urlsplit(raw.lower())
        port = parts.port
    except ValueError:
        return None
    schemes = ("http", "https") if allow_http else ("https",)
    if parts.scheme not in schemes or parts.username or parts.password:
        return None
    if parts.path not in ("", "/") or parts.query or parts.fragment:
        return None
    host = parts.hostname or ""
    wildcard = host.startswith("*.")
    if wildcard:
        if not allow_wildcard:
            return None
        base = host[2:]
        if "." not in base or not HOST_RE.match(base):
            return None
    elif not HOST_RE.match(host):
        return None
    netloc = host if port in (None, DEFAULT_PORTS[parts.scheme]) else f"{host}:{port}"
    return f"{parts.scheme}://{netloc}"


def origin_matches(origin: str, allowed: list[str]) -> bool:
    """¿`origin` (concreto) coincide con alguno de `allowed` (exactos o `scheme://*.dominio`)?"""
    concrete = normalize_origin(origin, allow_http=True, allow_wildcard=False)
    if concrete is None:
        return False
    scheme, _, netloc = concrete.partition("://")
    host, _, port = netloc.partition(":")
    for item in allowed:
        if item == concrete:
            return True
        a_scheme, _, a_netloc = item.partition("://")
        a_host, _, a_port = a_netloc.partition(":")
        if a_host.startswith("*.") and a_scheme == scheme and a_port == port:
            base = a_host[2:]
            if host.endswith("." + base) and len(host) > len(base) + 1:
                return True
    return False


# ------------------------------------------------------------------ configuración completa
def _text_ok(value, limit: int) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return "Texto obligatorio."
    if len(value) > limit:
        return f"Máximo {limit} caracteres."
    if FORBIDDEN_TEXT.search(value):
        return "Solo texto plano (sin < > ni caracteres de control)."
    return None


def _theme(theme, errors: dict) -> dict:
    if not isinstance(theme, dict):
        errors["theme"] = ["Debe ser un objeto."]
        return dict(DEFAULT_THEME)
    unknown = sorted(set(theme) - set(DEFAULT_THEME))
    if unknown:
        errors["theme"] = [f"Claves no permitidas: {', '.join(unknown)}"]
    out = {**DEFAULT_THEME, **{k: v for k, v in theme.items() if k in DEFAULT_THEME}}
    for key in ("primary", "background", "text"):
        if not isinstance(out[key], str) or not HEX_RE.match(out[key]):
            errors[f"theme.{key}"] = ["Color #RRGGBB."]
        else:
            out[key] = out[key].lower()
    radius = out["radius"]
    if isinstance(radius, bool) or not isinstance(radius, int) or not 0 <= radius <= 24:
        errors["theme.radius"] = ["Entero entre 0 y 24."]
    if out["font"] not in FONTS:
        errors["theme.font"] = [f"Uno de: {', '.join(FONTS)}"]
    if out["position"] not in POSITIONS:
        errors["theme.position"] = [f"Uno de: {', '.join(POSITIONS)}"]
    if out["launcher_icon"] not in ICONS:
        errors["theme.launcher_icon"] = [f"Uno de: {', '.join(ICONS)}"]
    colors_ok = not any(f"theme.{k}" in errors for k in ("primary", "background", "text"))
    if colors_ok:
        if contrast_ratio(out["text"], out["background"]) < AA:
            errors["theme.text"] = ["Contraste texto/fondo menor a 4,5:1 (WCAG AA)."]
        if contrast_ratio(on_color(out["primary"]), out["primary"]) < AA:
            errors["theme.primary"] = ["El color primario no permite texto legible (contraste AA)."]
    return out


def _texts(texts, errors: dict) -> dict:
    if not isinstance(texts, dict):
        errors["texts"] = ["Debe ser un objeto."]
        return dict(DEFAULT_TEXTS)
    unknown = sorted(set(texts) - set(DEFAULT_TEXTS))
    if unknown:
        errors["texts"] = [f"Claves no permitidas: {', '.join(unknown)}"]
    out = {**DEFAULT_TEXTS, **{k: v for k, v in texts.items() if k in DEFAULT_TEXTS}}
    for key, limit in TEXT_LIMITS.items():
        if problem := _text_ok(out[key], limit):
            errors[f"texts.{key}"] = [problem]
    return out


def _avatar(url, errors: dict, *, local: bool) -> str:
    if url in (None, ""):
        return ""
    schemes = ("http", "https") if local else ("https",)
    parts = urlsplit(url) if isinstance(url, str) else None
    if parts is None or len(url) > 300 or parts.scheme not in schemes or not parts.hostname:
        errors["avatar_url"] = [f"URL {' o '.join(schemes)} de máximo 300 caracteres."]
    elif parts.username or parts.password:
        errors["avatar_url"] = ["Sin credenciales en la URL."]
    return url if isinstance(url, str) else ""


def _origins(origins, errors: dict, *, local: bool) -> list[str]:
    if origins in (None, ""):
        return []
    if not isinstance(origins, list) or len(origins) > MAX_ORIGINS:
        errors["allowed_origins"] = [f"Lista de máximo {MAX_ORIGINS} orígenes."]
        return []
    out: list[str] = []
    bad = []
    for raw in origins:
        norm = normalize_origin(raw, allow_http=local) if isinstance(raw, str) else None
        if norm is None:
            bad.append(str(raw)[:80])
        elif norm not in out:
            out.append(norm)
    if bad:
        scheme = "http(s)" if local else "https"
        errors["allowed_origins"] = [
            f"Origen no válido ({scheme}://host[:puerto] o {scheme}://*.dominio): {b}" for b in bad
        ]
    return out


def validate_config(doc, *, local: bool = False) -> tuple[dict, dict[str, list[str]]]:
    """Devuelve (configuración normalizada con valores por defecto, errores por campo)."""
    errors: dict[str, list[str]] = {}
    if not isinstance(doc, dict):
        return default_config(), {"non_field_errors": ["La configuración debe ser un objeto."]}
    unknown = sorted(set(doc) - TOP_KEYS)
    if unknown:
        errors["non_field_errors"] = [f"Claves no permitidas: {', '.join(unknown)}"]
    config = {
        "theme": _theme(doc.get("theme", {}), errors),
        "texts": _texts(doc.get("texts", {}), errors),
        "avatar_url": _avatar(doc.get("avatar_url", ""), errors, local=local),
        "allowed_origins": _origins(doc.get("allowed_origins", []), errors, local=local),
    }
    return config, errors


def default_config() -> dict:
    return {"theme": dict(DEFAULT_THEME), "texts": dict(DEFAULT_TEXTS), "avatar_url": "", "allowed_origins": []}


def public_view(config: dict) -> dict:
    """Lo que ve el navegador: tema (con su color de texto calculado) y textos. Nunca orígenes."""
    theme = {**DEFAULT_THEME, **(config.get("theme") or {})}
    theme["on_primary"] = on_color(theme["primary"])
    theme["font_stack"] = FONTS.get(theme["font"], FONTS["system"])
    return {
        "theme": theme,
        "texts": {**DEFAULT_TEXTS, **(config.get("texts") or {})},
        "avatar_url": config.get("avatar_url") or "",
    }
