import os

os.environ.setdefault("DJANGO_ENV", "local")
os.environ.setdefault("LOG_FORMAT", "plain")

import dj_database_url  # noqa: E402

from .settings import *  # noqa: F401,F403,E402

# Por defecto SQLite en memoria (rápido). Para validar bloqueos reales:
#   TEST_DATABASE_URL=postgres://... python -m pytest
DATABASES = {
    "default": dj_database_url.parse(os.environ["TEST_DATABASE_URL"])
    if os.environ.get("TEST_DATABASE_URL")
    else {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}
}
CELERY_TASK_ALWAYS_EAGER = True
CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}
# Caché en memoria por defecto. Para validar cache.add/incr atómicos (nonces, bulkhead, rate) en Redis real:
#   TEST_REDIS_URL=redis://localhost:6379/15 python -m pytest
CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": os.environ["TEST_REDIS_URL"]}
    if os.environ.get("TEST_REDIS_URL")
    else {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}
}
INTEGRATIONS = {**INTEGRATIONS, "MODE": "mock", "RETRY_BASE_SECONDS": 0.0, "RETRY_MAX_SECONDS": 0.0}  # noqa: F405
AI = {**AI, "PROVIDER": "kb"}  # noqa: F405
ADMIN_REQUIRE_MFA = False
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]  # solo tests (velocidad)
# Plataforma de integración: sin esperas entre reintentos en los tests.
INTEGRATION_PLATFORM = {  # noqa: F405
    **INTEGRATION_PLATFORM,  # noqa: F405
    "PROCESS_RETRY_BASE_S": 0.0,
    "PROCESS_RETRY_CAP_S": 0.0,
    "CALLBACK_RETRY_BASE_S": 0.0,
    "CALLBACK_RETRY_CAP_S": 0.0,
    "CALLBACK_ALLOW_HOSTS": [],
    "SLACK_ALERT_WEBHOOK_URL": "",
}
# Omnicanal (U2): Graph API simulada y sin esperas entre reintentos.
CHANNELS_PLATFORM = {  # noqa: F405
    **CHANNELS_PLATFORM,  # noqa: F405
    "MOCK_TRANSPORT": True,
    "SEND_RETRY_BASE_S": 0.0,
    "SEND_RETRY_CAP_S": 0.0,
    "PROCESS_RETRY_BASE_S": 0.0,
    "PROCESS_RETRY_CAP_S": 0.0,
}
WIDGET_PUBLIC_URL = "http://localhost:5173"
WIDGET_DEV_SERVER = False
CONSOLE_ORIGIN = "http://localhost:5174"
