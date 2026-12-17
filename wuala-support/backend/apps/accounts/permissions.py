"""Permisos reutilizables (SEC-A1-06): un solo criterio de "supervisor" en todo el sistema."""

from __future__ import annotations

from rest_framework.permissions import SAFE_METHODS, BasePermission


def is_supervisor(user) -> bool:
    if not (user and user.is_authenticated):
        return False
    agent = getattr(user, "agent", None)
    return bool(user.is_staff or (agent and agent.is_supervisor))


def is_agent(user) -> bool:
    return bool(user and user.is_authenticated and (user.is_staff or getattr(user, "agent", None)))


class IsSupervisor(BasePermission):
    """Solo staff o agentes supervisores (gestión: tokens, integraciones, contratos)."""

    def has_permission(self, request, view):
        return is_supervisor(request.user)


class IsAgent(BasePermission):
    """Cualquier agente autenticado (o staff)."""

    def has_permission(self, request, view):
        return is_agent(request.user)


class SupervisorWrite(BasePermission):
    """Agentes autenticados leen; supervisores (o staff) escriben."""

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return True
        return is_supervisor(user)
