"""Conteo de sockets abiertos por agente (un agente puede tener varias pestañas)."""

from django.core.cache import cache

TTL = 60 * 60 * 12


def _key(agent_id):
    return f"presence:agent:{agent_id}"


def connect(agent_id) -> int:
    key = _key(agent_id)
    cache.add(key, 0, TTL)
    return cache.incr(key)


def disconnect(agent_id) -> int:
    key = _key(agent_id)
    try:
        n = cache.decr(key)
    except ValueError:
        n = 0
    if n <= 0:
        cache.set(key, 0, TTL)
        n = 0
    return n


def connections(agent_id) -> int:
    return int(cache.get(_key(agent_id)) or 0)
