"""
Logging estructurado (SECURITY-03 / NFR-S10).

- `request_id` por petición HTTP, conexión WS y tarea Celery (contextvar).
- Salida JSON a stdout, recolectada por la plataforma de logs.
- `RedactFilter` enmascara secretos y PII antes de emitir.
"""

from __future__ import annotations

import contextvars
import json
import logging
import re
import uuid
from datetime import UTC, datetime

_request_id: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

SECRET_KEYS = re.compile(r"(password|passwd|secret|token|authorization|api[_-]?key)", re.I)
# `clave=valor` o `"clave": "valor"` con clave sensible
SECRET_PAIR = re.compile(
    r"""(?P<k>["']?(?:password|passwd|secret|token|authorization|api[_-]?key|access|refresh)["']?\s*[:=]\s*)"""
    r"""(?P<q>["']?)(?P<v>[^"'\s,&}]+)""",
    re.I,
)
BEARER = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.I)
# Tokens de integración (amendment-1): solo queda visible el prefijo público.
INTEGRATION_TOKEN = re.compile(r"\b(wst_[a-z2-7]{8})_[A-Za-z0-9_\-]+")
# Firmas HMAC (X-WS-Signature / X-Hub-Signature-256).
SIGNATURE = re.compile(r"(sha256=)[0-9a-fA-F]{8,}")
EMAIL = re.compile(r"([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")
PHONE = re.compile(r"(?<!\d)(\+?\d[\d\s-]{6,}\d)(?!\d)")


def new_request_id() -> str:
    return uuid.uuid4().hex


def get_request_id() -> str:
    return _request_id.get()


def set_request_id(value: str | None) -> contextvars.Token:
    return _request_id.set(value or new_request_id())


def reset_request_id(token: contextvars.Token) -> None:
    _request_id.reset(token)


def redact(text: str) -> str:
    text = INTEGRATION_TOKEN.sub(r"\1***", text)
    text = SIGNATURE.sub(r"\1***", text)
    text = BEARER.sub(r"\1***", text)
    text = SECRET_PAIR.sub(lambda m: f"{m['k']}{m['q']}***", text)
    text = EMAIL.sub(r"\1***@\2", text)
    return PHONE.sub("***", text)


class RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "request_id"):
            record.request_id = get_request_id()
        return True


class RedactFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # noqa: BLE001 - un mensaje mal formado no debe romper el logging
            return True
        record.msg = redact(message)
        record.args = ()
        return True


class JsonFormatter(logging.Formatter):
    RESERVED = set(vars(logging.makeLogRecord({})).keys()) | {"message", "request_id", "asctime"}

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "request_id": getattr(record, "request_id", get_request_id()),
            "msg": record.getMessage(),
        }
        for key, value in record.__dict__.items():
            if key not in self.RESERVED and not key.startswith("_"):
                payload[key] = "***" if SECRET_KEYS.search(key) else value
        if record.exc_info:
            payload["exc"] = redact(self.formatException(record.exc_info))
        return json.dumps(payload, default=str, ensure_ascii=False)
