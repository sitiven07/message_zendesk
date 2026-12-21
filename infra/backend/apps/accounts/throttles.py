"""Protección contra fuerza bruta en el login (SECURITY-12 / BR-30)."""

import hashlib

from rest_framework.throttling import SimpleRateThrottle


class LoginIPThrottle(SimpleRateThrottle):
    scope = "login_ip"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class LoginUserThrottle(SimpleRateThrottle):
    """Limita intentos por nombre de usuario (aunque el atacante rote IPs)."""

    scope = "login_user"

    def get_cache_key(self, request, view):
        username = str(request.data.get("username", "") if hasattr(request, "data") else "").strip().lower()
        if not username:
            return None
        ident = hashlib.sha256(username.encode()).hexdigest()[:32]
        return self.cache_format % {"scope": self.scope, "ident": ident}
