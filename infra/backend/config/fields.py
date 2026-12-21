"""
Campo cifrado en reposo (NFR-S16, P-SEG-04).

Los secretos de firma de las integraciones deben poder leerse para verificar el
HMAC, así que no basta con un hash: se guardan cifrados con Fernet (AES-128-CBC
+ HMAC-SHA256). `FIELD_ENCRYPTION_KEY` admite varias claves separadas por coma
(MultiFernet): la primera cifra, todas descifran → rotación sin downtime.
"""

from __future__ import annotations

import base64
import hashlib
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import models


@lru_cache(maxsize=4)
def _fernet(keys: tuple[str, ...], secret_key: str) -> MultiFernet:
    if not keys:
        # Solo en local (settings exige la clave fuera de local): derivada de SECRET_KEY.
        derived = base64.urlsafe_b64encode(hashlib.sha256(f"{secret_key}:field-encryption".encode()).digest())
        keys = (derived.decode(),)
    try:
        return MultiFernet([Fernet(k.encode()) for k in keys])
    except ValueError as exc:
        msg = "FIELD_ENCRYPTION_KEY inválida: debe ser una clave Fernet (base64 de 32 bytes)"
        raise ImproperlyConfigured(msg) from exc


def fernet() -> MultiFernet:
    return _fernet(tuple(getattr(settings, "FIELD_ENCRYPTION_KEYS", ()) or ()), settings.SECRET_KEY)


def encrypt(value: str) -> str:
    return fernet().encrypt(value.encode()).decode()


def decrypt(value: str) -> str:
    try:
        return fernet().decrypt(value.encode()).decode()
    except InvalidToken as exc:
        raise ImproperlyConfigured(
            "No se pudo descifrar un secreto: FIELD_ENCRYPTION_KEY no coincide con la usada al cifrar"
        ) from exc


class EncryptedCharField(models.CharField):
    """CharField que cifra al guardar y descifra al leer. No admite búsquedas por valor."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("max_length", 255)
        super().__init__(*args, **kwargs)

    def from_db_value(self, value, expression, connection):
        if not value:
            return value
        return decrypt(value)

    def get_prep_value(self, value):
        value = super().get_prep_value(value)
        if not value:
            return value
        return encrypt(value)
