"""Registro de adaptadores por tipo de canal (FR-07: un canal nuevo = un adaptador más)."""

from __future__ import annotations

from types import ModuleType

from . import messenger, whatsapp

ADAPTERS: dict[str, ModuleType] = {whatsapp.KIND: whatsapp, messenger.KIND: messenger}


def get(kind: str) -> ModuleType | None:
    return ADAPTERS.get(kind)
