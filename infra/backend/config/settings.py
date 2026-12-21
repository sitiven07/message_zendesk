"""
Configuración de Wuala Support.

Todo lo sensible o dependiente del entorno se lee de variables de entorno.
Es **segura por defecto** (producción): `DJANGO_ENV=local` activa los valores
cómodos de desarrollo (DEBUG, SQLite, CORS de localhost, clave de desarrollo).

  - Producción / compose: ver `.env.example`.
  - Desarrollo local sin Docker: ver `.env.local.example` (`make dev`).
"""

import os
from datetime import timedelta
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def env(key, default=None):
    return os.environ.get(key, default)


def env_bool(key, default=False):
    return str(os.environ.get(key, default)).lower() in {"1", "true", "yes", "on"}


def env_list(key, default=""):
    return [x.strip() for x in os.environ.get(key, default).split(",") if x.strip()]


# --- Entorno -----------------------------------------------------------------
DJANGO_ENV = env("DJANGO_ENV", "production").lower()
if DJANGO_ENV not in {"local", "production"}:
    raise ImproperlyConfigured("DJANGO_ENV debe ser 'local' o 'production'")
IS_LOCAL = DJANGO_ENV == "local"

DEBUG = env_bool("DJANGO_DEBUG", IS_LOCAL)

_DEV_SECRET = "dev-only-insecure-key-never-use-in-production-0123456789abcdef"
SECRET_KEY = env("DJANGO_SECRET_KEY") or (_DEV_SECRET if IS_LOCAL else "")
if not IS_LOCAL and (len(SECRET_KEY) < 50 or SECRET_KEY.startswith(("dev-only", "cambia-esto"))):
    raise ImproperlyConfigured(
        "DJANGO_SECRET_KEY es obligatoria (>= 50 caracteres aleatorios) fuera de DJANGO_ENV=local"
    )

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1" if IS_LOCAL else "")
if not IS_LOCAL and (not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS):
    raise ImproperlyConfigured("DJANGO_ALLOWED_HOSTS debe listar los hosts reales (sin '*') fuera de DJANGO_ENV=local")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django_otp",
    "django_otp.plugins.otp_totp",
    "corsheaders",
    "rest_framework",
    "channels",
    "drf_spectacular",
    "apps.accounts",
    "apps.knowledge",
    "apps.conversations",
    "apps.integrations",
    "apps.alerts",
    "apps.contracts",
    "apps.omnichannel",
    "apps.widgets",
]

MIDDLEWARE = [
    "config.middleware.RequestIdMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "config.middleware.SecurityHeadersMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django_otp.middleware.OTPMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {
    "default": dj_database_url.config(
        default=env("DATABASE_URL", f"sqlite:///{BASE_DIR / 'db.sqlite3'}"),
        conn_max_age=int(env("DB_CONN_MAX_AGE", "60")),
    )
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LANGUAGE_CODE = "es-co"
TIME_ZONE = "America/Bogota"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Límite de tamaño de cuerpo (SECURITY-05 / NFR-S12)
DATA_UPLOAD_MAX_MEMORY_SIZE = int(env("DATA_UPLOAD_MAX_MEMORY_SIZE", str(1024 * 1024)))

# --- CORS / CSRF (sin comodines) ----------------------------------------------
_LOCAL_ORIGINS = "http://localhost:5173,http://localhost:5174,http://127.0.0.1:5173,http://127.0.0.1:5174"
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", _LOCAL_ORIGINS if IS_LOCAL else "")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", _LOCAL_ORIGINS if IS_LOCAL else "")

# --- HTTPS y cabeceras (producción) --------------------------------------------
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
X_FRAME_OPTIONS = "DENY"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
if not IS_LOCAL:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", True)
    SECURE_REDIRECT_EXEMPT = [r"^health/$", r"^api/health/ready/$"]
    SECURE_HSTS_SECONDS = int(env("DJANGO_HSTS_SECONDS", "31536000"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = env_bool("DJANGO_HSTS_PRELOAD", False)
    if not SECURE_HSTS_PRELOAD:
        # El preload en navegadores es prácticamente irreversible: se activa
        # explícitamente (DJANGO_HSTS_PRELOAD=1) cuando el dominio esté listo.
        SILENCED_SYSTEM_CHECKS = ["security.W021"]
    SESSION_COOKIE_SECURE = env_bool("DJANGO_SECURE_COOKIES", True)
    CSRF_COOKIE_SECURE = env_bool("DJANGO_SECURE_COOKIES", True)

# CSP: API/JSON sin recursos externos. El admin de Django usa atributos style
# en línea (justificación documentada: solo bajo /admin/, solo estilos).
CONTENT_SECURITY_POLICY = env(
    "CONTENT_SECURITY_POLICY",
    "default-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'",
)
CONTENT_SECURITY_POLICY_ADMIN = CONTENT_SECURITY_POLICY + "; style-src 'self' 'unsafe-inline'"

# MFA (TOTP) obligatoria en el admin fuera de local (SECURITY-12)
ADMIN_REQUIRE_MFA = env_bool("ADMIN_REQUIRE_MFA", not IS_LOCAL)
OTP_TOTP_ISSUER = "Wuala Support"

# --- REST / JWT ---
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.LimitOffsetPagination",
    "PAGE_SIZE": 50,
    "EXCEPTION_HANDLER": "config.exceptions.exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_THROTTLE_RATES": {
        "login_ip": env("LOGIN_RATE_IP", "5/min"),
        "login_user": env("LOGIN_RATE_USER", "10/hour"),
    },
}
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(hours=int(env("JWT_ACCESS_HOURS", "8"))),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
}

# --- Redis: capa de canales (WebSocket pub/sub) y caché (presencia, resiliencia) ---
REDIS_URL = env("REDIS_URL")
if REDIS_URL:
    CHANNEL_LAYERS = {
        "default": {
            "BACKEND": "channels_redis.core.RedisChannelLayer",
            "CONFIG": {"hosts": [REDIS_URL], "capacity": 1500, "expiry": 30},
        }
    }
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": REDIS_URL,
        }
    }
else:  # desarrollo/tests sin Redis
    CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

# --- Celery (RabbitMQ como broker) ---
CELERY_BROKER_URL = env("CELERY_BROKER_URL", "amqp://guest:guest@localhost:5672//")
# En local sin RabbitMQ: CELERY_TASK_ALWAYS_EAGER=1 (ver .env.local.example).
CELERY_TASK_ALWAYS_EAGER = env_bool("CELERY_TASK_ALWAYS_EAGER", False)
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_TASK_IGNORE_RESULT = True
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_BROKER_CONNECTION_TIMEOUT = float(env("CELERY_BROKER_CONNECTION_TIMEOUT", "3"))
CELERY_BROKER_TRANSPORT_OPTIONS = {"max_retries": 1}
CELERY_TASK_DEFAULT_QUEUE = "default"
CELERY_TASK_ROUTES = {
    # amendment-1: colas aisladas (AD-09). Nombres exactos: tienen prioridad sobre los comodines.
    "apps.integrations.tasks.process_inbound": {"queue": "ingest"},
    "apps.integrations.tasks.requeue_stale_inbound": {"queue": "ingest"},
    "apps.integrations.tasks.purge_integration_data": {"queue": "ingest"},
    "apps.integrations.tasks.deliver_callback": {"queue": "callbacks"},
    "apps.alerts.tasks.*": {"queue": "callbacks"},
    "apps.contracts.tasks.*": {"queue": "ingest"},
    # U2: entrada de Meta por la cola de ingesta; salida a canales por la de callbacks.
    "apps.omnichannel.tasks.process_channel_inbound": {"queue": "ingest"},
    "apps.omnichannel.tasks.requeue_stale_channel_inbound": {"queue": "ingest"},
    "apps.omnichannel.tasks.deliver_message": {"queue": "callbacks"},
    "apps.omnichannel.tasks.purge_channel_data": {"queue": "default"},
    "apps.knowledge.tasks.*": {"queue": "ai"},
    "apps.integrations.tasks.*": {"queue": "integrations"},
    "apps.conversations.tasks.*": {"queue": "default"},
}
CELERY_BEAT_SCHEDULE = {
    "assign-queued-conversations": {
        "task": "apps.conversations.tasks.assign_queued_conversations",
        "schedule": float(env("ASSIGN_SWEEP_SECONDS", "10")),
    },
    "requeue-orphaned-conversations": {
        "task": "apps.conversations.tasks.requeue_orphaned_conversations",
        "schedule": 60.0,
    },
    "close-inactive-conversations": {
        "task": "apps.conversations.tasks.close_inactive_conversations",
        "schedule": 300.0,
    },
    "escalate-stuck-conversations": {
        "task": "apps.conversations.tasks.escalate_stuck_conversations",
        "schedule": float(env("STUCK_SWEEP_SECONDS", "30")),
    },
    "requeue-stale-inbound": {
        "task": "apps.integrations.tasks.requeue_stale_inbound",
        "schedule": 60.0,
    },
    "purge-integration-data": {
        "task": "apps.integrations.tasks.purge_integration_data",
        "schedule": 86400.0,
    },
    "purge-contract-data": {
        "task": "apps.contracts.tasks.purge_contract_data",
        "schedule": 86400.0,
    },
    "requeue-stale-channel-inbound": {
        "task": "apps.omnichannel.tasks.requeue_stale_channel_inbound",
        "schedule": 60.0,
    },
    "purge-channel-data": {
        "task": "apps.omnichannel.tasks.purge_channel_data",
        "schedule": 86400.0,
    },
}

# --- Reglas de negocio del flujo (diagrama "Base de conocimiento nivel 1") ---
SUPPORT = {
    # Al llegar a este número de respuestas "NO", el caso escala a humano.
    "MAX_BOT_ATTEMPTS": int(env("SUPPORT_MAX_BOT_ATTEMPTS", "2")),
    # Nivel al que se escala ("Escala a tercer nivel").
    "ESCALATION_LEVEL": int(env("SUPPORT_ESCALATION_LEVEL", "3")),
    "AUTO_ASSIGN": env_bool("SUPPORT_AUTO_ASSIGN", True),
    # Segundos de gracia antes de marcar offline a un agente sin sockets.
    "AGENT_OFFLINE_GRACE": int(env("SUPPORT_AGENT_OFFLINE_GRACE", "30")),
    # Minutos sin actividad para cerrar conversaciones abandonadas en el bot.
    "BOT_IDLE_CLOSE_MINUTES": int(env("SUPPORT_BOT_IDLE_CLOSE_MINUTES", "30")),
    # Segundos máximos esperando IA/integración antes de escalar a humano (BR-01).
    "STUCK_ESCALATE_SECONDS": int(env("SUPPORT_STUCK_ESCALATE_SECONDS", "60")),
    # Reintentos de tareas ante errores inesperados (RF-02.1).
    "TASK_MAX_RETRIES": int(env("SUPPORT_TASK_MAX_RETRIES", "2")),
    # Límite de nuevas sesiones del widget por IP (anti-abuso).
    "WIDGET_SESSION_RATE": env("SUPPORT_WIDGET_SESSION_RATE", "20/min"),
    "WIDGET_TOKEN_MAX_AGE": int(env("SUPPORT_WIDGET_TOKEN_MAX_AGE", str(60 * 60 * 24))),
    # Tamaño máximo de un frame WebSocket entrante (bytes).
    "WS_MAX_FRAME_BYTES": int(env("SUPPORT_WS_MAX_FRAME_BYTES", str(64 * 1024))),
}

# --- IA (opcional). Sin API key se responde directo desde la base de conocimiento ---
AI = {
    "PROVIDER": env("AI_PROVIDER", "kb"),  # "kb" | "anthropic"
    "API_KEY": env("ANTHROPIC_API_KEY", ""),
    "MODEL": env("AI_MODEL", "claude-sonnet-5-5"),
    "TIMEOUT": float(env("AI_TIMEOUT", "20")),
    "RATE": env("AI_RATE", "5/s"),  # límite saliente hacia el proveedor de IA (INT-OUT-01)
    "RETRIES": int(env("AI_RETRIES", "1")),  # reintentos ante 429/5xx/red (INT-OUT-02)
}

# --- Integración directa con la API de Wuala vía OpenAPI (sin Zendesk ni n8n) ---
INTEGRATIONS = {
    "MODE": env("INTEGRATIONS_MODE", "mock"),  # "mock" | "live"
    "WUALA_OPENAPI_SPEC": env("WUALA_OPENAPI_SPEC", ""),  # ruta o URL; vacío = spec incluido
    "WUALA_API_URL": env("WUALA_API_URL", ""),
    "WUALA_API_TOKEN": env("WUALA_API_TOKEN", ""),
    "WUALA_USER": env("WUALA_USER", ""),
    "WUALA_PASS": env("WUALA_PASS", ""),
    "HTTP_TIMEOUT": float(env("INTEGRATIONS_HTTP_TIMEOUT", "15")),
    # Rate limit saliente "N/s" (INT-OUT-01). Ajustar al límite publicado por Wuala.
    "WUALA_API_RATE": env("WUALA_API_RATE", "10/s"),
    # Reintentos de LECTURAS (GET) ante 429/5xx/red (INT-OUT-02). Las escrituras nunca se reintentan.
    "READ_RETRIES": int(env("INTEGRATIONS_READ_RETRIES", "2")),
    "RETRY_BASE_SECONDS": float(env("INTEGRATIONS_RETRY_BASE_SECONDS", "0.5")),
    "RETRY_MAX_SECONDS": float(env("INTEGRATIONS_RETRY_MAX_SECONDS", "5")),
    # Circuit breaker por proveedor (INT-OUT-03).
    "CB_FAILURES": int(env("INTEGRATIONS_CB_FAILURES", "5")),
    "CB_COOLDOWN_SECONDS": float(env("INTEGRATIONS_CB_COOLDOWN_SECONDS", "30")),
}

# --- Triage externo (servicio RAG/IA de Cristian) --------------------------------
EXTERNAL_TRIAGE = {
    "URL": env("EXTERNAL_TRIAGE_URL", ""),    # e.g. http://192.168.8.231:8005
    "TOKEN": env("EXTERNAL_TRIAGE_TOKEN", ""),
    "CHANNEL_ID": int(env("EXTERNAL_TRIAGE_CHANNEL_ID", "1")),
    "TIMEOUT": float(env("EXTERNAL_TRIAGE_TIMEOUT", "15")),
}

# --- Plataforma de integración (amendment-1, U1) --------------------------------
# Clave de cifrado de secretos de firma (Fernet, base64 de 32 bytes). Lista separada
# por comas para rotar (la primera cifra; todas descifran). Obligatoria fuera de local.
FIELD_ENCRYPTION_KEYS = env_list("FIELD_ENCRYPTION_KEY")
if not FIELD_ENCRYPTION_KEYS and not IS_LOCAL:
    raise ImproperlyConfigured(
        "FIELD_ENCRYPTION_KEY es obligatoria fuera de DJANGO_ENV=local "
        '(python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")'
    )

INTEGRATION_PLATFORM = {
    "INGEST_MAX_PENDING": int(env("INGEST_MAX_PENDING", "1000")),
    "INGEST_RATE": env("INGEST_RATE", "120/m"),
    "INGEST_MAX_BYTES": int(env("INGEST_MAX_BYTES", str(64 * 1024))),
    "SIGNATURE_WINDOW_S": int(env("SIGNATURE_WINDOW_S", "300")),
    "NONCE_TTL_S": int(env("NONCE_TTL_S", "600")),
    "TOKEN_DEFAULT_DAYS": int(env("TOKEN_DEFAULT_DAYS", "90")),
    "TOKEN_MAX_DAYS": int(env("TOKEN_MAX_DAYS", "365")),
    "TOKEN_GRACE_HOURS": int(env("TOKEN_GRACE_HOURS", "24")),
    "RETENTION_DAYS": int(env("RETENTION_DAYS", "30")),
    "ALERT_RETENTION_DAYS": int(env("ALERT_RETENTION_DAYS", "90")),
    "CONTRACT_BUDGET_S": float(env("CONTRACT_BUDGET_S", "5")),
    "PROCESS_RETRIES": int(env("INGEST_PROCESS_RETRIES", "3")),
    "PROCESS_RETRY_BASE_S": float(env("INGEST_PROCESS_RETRY_BASE_S", "1")),
    "PROCESS_RETRY_CAP_S": float(env("INGEST_PROCESS_RETRY_CAP_S", "30")),
    "CALLBACK_RETRIES": int(env("CALLBACK_RETRIES", "5")),
    "CALLBACK_RETRY_BASE_S": float(env("CALLBACK_RETRY_BASE_S", "2")),
    "CALLBACK_RETRY_CAP_S": float(env("CALLBACK_RETRY_CAP_S", "60")),
    "CALLBACK_TIMEOUT_S": float(env("CALLBACK_TIMEOUT_S", "5")),
    "CALLBACK_MAX_RESPONSE_BYTES": 64 * 1024,
    # Solo se respeta con DJANGO_ENV=local (p. ej. 127.0.0.1 para el smoke E2E).
    "CALLBACK_ALLOW_HOSTS": env_list("CALLBACK_ALLOW_HOSTS") if IS_LOCAL else [],
    "CALLBACK_REQUIRE_HTTPS": not IS_LOCAL,
    "BULKHEAD": {
        "wuala": int(env("BULKHEAD_WUALA", "10")),
        "meta": int(env("BULKHEAD_META", "10")),
        "slack": int(env("BULKHEAD_SLACK", "2")),
        "anthropic": int(env("BULKHEAD_ANTHROPIC", "5")),
        "callbacks": int(env("BULKHEAD_CALLBACKS", "20")),
        "callbacks_per_integration": int(env("BULKHEAD_CALLBACKS_PER_INTEGRATION", "4")),
    },
    "BULKHEAD_TTL_S": int(env("BULKHEAD_TTL_S", "60")),
    "RATES": {
        "slack": env("RATE_SLACK", "1/s"),
        "meta": env("RATE_META", "20/s"),
    },
    "SLACK_ALERT_WEBHOOK_URL": env("SLACK_ALERT_WEBHOOK_URL", ""),
    "ALERT_SILENCE_S": int(env("ALERT_SILENCE_S", "300")),
}

# --- Omnicanal (amendment-1, U2) ----------------------------------------------------
# Las credenciales de Meta NUNCA van aquí: cada Channel guarda el NOMBRE de su variable.
CHANNELS_PLATFORM = {
    "META_GRAPH_BASE": env("META_GRAPH_BASE", "https://graph.facebook.com/v21.0"),
    "META_CONNECT_TIMEOUT_S": float(env("META_CONNECT_TIMEOUT_S", "3")),
    "META_READ_TIMEOUT_S": float(env("META_READ_TIMEOUT_S", "10")),
    "WINDOW_HOURS": int(env("CHANNELS_WINDOW_HOURS", "24")),
    "SEND_RETRIES": int(env("CHANNELS_SEND_RETRIES", "5")),
    "SEND_RETRY_BASE_S": float(env("CHANNELS_SEND_RETRY_BASE_S", "2")),
    "SEND_RETRY_CAP_S": float(env("CHANNELS_SEND_RETRY_CAP_S", "60")),
    "PROCESS_RETRIES": int(env("CHANNELS_PROCESS_RETRIES", "3")),
    "PROCESS_RETRY_BASE_S": float(env("CHANNELS_PROCESS_RETRY_BASE_S", "1")),
    "PROCESS_RETRY_CAP_S": float(env("CHANNELS_PROCESS_RETRY_CAP_S", "10")),
    "INBOUND_MAX_PENDING": int(env("CHANNELS_INBOUND_MAX_PENDING", "1000")),
    "INBOUND_MAX_BYTES": int(env("CHANNELS_INBOUND_MAX_BYTES", str(256 * 1024))),
    # Transporte simulado de Meta (pruebas y smoke). Prohibido en producción.
    "MOCK_TRANSPORT": env_bool("CHANNELS_MOCK_TRANSPORT", False),
}
if CHANNELS_PLATFORM["MOCK_TRANSPORT"] and not IS_LOCAL:
    raise ImproperlyConfigured("CHANNELS_MOCK_TRANSPORT solo se permite con DJANGO_ENV=local")

# --- Widget instalable (amendment-1, U2) ---------------------------------------------
# Origen público del widget: sirve /embed.js, /embed/frame/<key>/ (proxy al backend) y /assets.
WIDGET_PUBLIC_URL = env("WIDGET_PUBLIC_URL", "http://localhost:5173" if IS_LOCAL else "").rstrip("/")
# En dev la página del iframe carga el entry de Vite (/@vite/client + /src/embed-main.tsx).
WIDGET_DEV_SERVER = env_bool("WIDGET_DEV_SERVER", False) and IS_LOCAL
# Origen de la consola (vista previa en vivo del widget; U3).
CONSOLE_ORIGIN = env("CONSOLE_ORIGIN", "http://localhost:5174" if IS_LOCAL else "").rstrip("/")

SPECTACULAR_SETTINGS = {
    "TITLE": "Wuala Support API",
    "DESCRIPTION": "API v1: integraciones (tokens, webhook), contratos con Wuala, alertas, canales y widgets.",
    "VERSION": "1.0.0",
    "SCHEMA_PATH_PREFIX": r"/api/v1",
    "SERVE_INCLUDE_SCHEMA": False,
    # En producción la documentación solo es visible para staff (NFR-S27).
    "SERVE_PERMISSIONS": ["rest_framework.permissions.AllowAny"]
    if IS_LOCAL
    else ["rest_framework.permissions.IsAdminUser"],
    "COMPONENT_SPLIT_REQUEST": True,
    "PREPROCESSING_HOOKS": ["config.openapi.only_v1"],
}

LOG_FORMAT = env("LOG_FORMAT", "json")  # "json" | "plain"
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "request_id": {"()": "config.logging.RequestIdFilter"},
        "redact": {"()": "config.logging.RedactFilter"},
    },
    "formatters": {
        "json": {"()": "config.logging.JsonFormatter"},
        "plain": {"format": "%(asctime)s %(levelname)s %(name)s [%(request_id)s]: %(message)s"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": LOG_FORMAT if LOG_FORMAT in {"json", "plain"} else "json",
            "filters": ["request_id", "redact"],
        }
    },
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO")},
    "loggers": {
        # Eventos de seguridad (login fallido, 401/403/429, WS rechazado): base de alertas.
        "security": {"handlers": ["console"], "level": "INFO", "propagate": False},
        # Auditoría de gestión: tokens, integraciones, contratos, alertas (SEC-A1-07).
        "audit": {"handlers": ["console"], "level": "INFO", "propagate": False},
    },
}
