"""
Contrato de un adaptador de canal (FR-07) y funciones puras compartidas.

Un canal nuevo = un adaptador más en `ADAPTERS` (apps/omnichannel/adapters/__init__.py).
Las funciones puras (`layout`, `split_text`, `next_status`, `verify_meta_signature`) son el
objetivo de las pruebas basadas en propiedades (PBT-02/03/07/08/09).
"""

from __future__ import annotations

import hashlib
import hmac
from dataclasses import dataclass, field
from typing import Protocol

# ------------------------------------------------------------------ tipos


@dataclass(frozen=True, slots=True)
class InboundEvent:
    """Evento normalizado de Meta: un mensaje del cliente o un acuse de estado."""

    kind: str  # "message" | "status"
    entry_id: str  # phone_number_id / page_id: elige el canal
    external_id: str  # wamid / mid (mensaje) o id del mensaje saliente (acuse)
    thread_id: str  # wa_id / PSID
    text: str = ""
    value: str | None = None  # respuesta interactiva (botón, lista, quick reply)
    media: dict | None = None  # {"type", "id", "mime"} si no es texto
    profile_name: str = ""
    status: str = ""  # sent | delivered | read | failed (acuses)
    error: str = ""

    def as_payload(self) -> dict:
        data = {
            "text": self.text[:4096],
            "value": self.value,
            "media": self.media,
            "profile_name": self.profile_name[:120],
            "status": self.status,
            "error": self.error[:200],
        }
        return {k: v for k, v in data.items() if v}


@dataclass(frozen=True, slots=True)
class OutboundPayload:
    """Un envío HTTP a la Graph API (un mensaje lógico puede partirse en varios)."""

    body: dict = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class SendResult:
    external_id: str


class SendError(Exception):
    """Fallo al enviar. `category`: transient | permanent | recipient (BR-OUT-08)."""

    def __init__(self, category: str, code: str, message: str = ""):
        super().__init__(message or code)
        self.category = category
        self.code = code[:40]
        self.message = (message or code)[:300]


class ChannelAdapter(Protocol):
    kind: str
    max_text: int

    def entry_ids(self, doc: dict) -> list[str]: ...

    def parse(self, doc: dict) -> list[InboundEvent]: ...

    def render(self, text: str, options: list[dict], *, author: str = "") -> list[OutboundPayload]: ...

    def send(self, channel, thread_id: str, payload: OutboundPayload) -> SendResult: ...


# ------------------------------------------------------------------ firma (BR-IN-02)
def verify_meta_signature(app_secret: str, body: bytes, header: str | None) -> bool:
    """`X-Hub-Signature-256: sha256=<hex>` = HMAC-SHA256(body, app_secret). Tiempo constante."""
    if not app_secret or not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header[len("sha256=") :].strip().lower())


def sign_meta(app_secret: str, body: bytes) -> str:
    """Firma como la de Meta (pruebas y smoke)."""
    return "sha256=" + hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()


# ------------------------------------------------------------------ opciones (BR-OUT-04)
BUTTONS, LIST, QUICK_REPLIES, TEXT = "buttons", "list", "quick_replies", "text"


def layout(kind: str, n: int) -> str:
    """Formato de las opciones del bot según el canal y su cantidad (función pura)."""
    if n <= 0:
        return TEXT
    if kind == "whatsapp":
        if n <= 3:
            return BUTTONS
        return LIST if n <= 10 else TEXT
    if kind == "messenger":
        return QUICK_REPLIES if n <= 13 else TEXT
    return TEXT


def clip(text: str, limit: int) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: max(0, limit - 1)] + "…"


def numbered(text: str, options: list[dict]) -> str:
    """Texto numerado: el bot ya entiende la respuesta por número (`_match_option`)."""
    lines = [text] if text else []
    for i, opt in enumerate(options, start=1):
        label = str(opt.get("label", ""))
        lines.append(label if label.split(".", 1)[0].strip().isdigit() else f"{i}. {label}")
    return "\n".join(lines)


# ------------------------------------------------------------------ partición (BR-OUT-06)
def split_text(text: str, limit: int) -> list[str]:
    """
    Parte `text` en trozos de ≤ `limit` caracteres, prefiriendo cortes en saltos de línea y
    luego en espacios. Propiedad: "".join(partes) == text salvo los separadores del corte.
    """
    if limit <= 0:
        raise ValueError("limit debe ser > 0")
    parts: list[str] = []
    rest = text
    while len(rest) > limit:
        window = rest[:limit]
        cut = window.rfind("\n")
        if cut <= 0:
            cut = window.rfind(" ")
        if cut <= 0:
            parts.append(window)
            rest = rest[limit:]
            continue
        parts.append(rest[:cut])
        rest = rest[cut + 1 :]
    if rest or not parts:
        parts.append(rest)
    return parts


# ------------------------------------------------------------------ acuses (BR-OUT-09)
ORDER = {"pending": 0, "sent": 1, "delivered": 2, "read": 3}
TERMINAL = {"failed", "blocked_window"}


def next_status(current: str, incoming: str) -> str:
    """
    Estado resultante de un acuse: solo avanza (pending < sent < delivered < read);
    `failed`/`blocked_window` son absorbentes; `failed` de Meta solo se acepta antes de `read`.
    """
    if current in TERMINAL:
        return current
    if incoming == "failed":
        return current if current == "read" else "failed"
    if incoming not in ORDER:
        return current
    return incoming if ORDER[incoming] > ORDER.get(current, 0) else current
