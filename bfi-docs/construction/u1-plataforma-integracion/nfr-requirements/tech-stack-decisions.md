# Decisiones de stack: amendment-1

Stack base sin cambios: Django 5.2, DRF 3.18, Channels, Celery 5.7, Postgres 16, Redis 7, RabbitMQ 3.13, React 18, Vite 5 y Node 18 (local) / 22 (imágenes).

## Backend (nuevas, vía `requirements.in` + `make lock`, con hashes)

| Paquete | Rango | Versión del lock (2026-12-17) | Uso | Por qué |
|---|---|---|---|---|
| `jsonschema` | `>=4.23,<5` | 4.26.0 | `Contract.input_schema` (Draft 2020-12) | Implementación de referencia y estable; un validador propio sería frágil |
| `drf-spectacular` | `>=0.28,<0.31` | 0.30.0 | OpenAPI 3.1 + Swagger UI (`/api/schema/`, `/api/docs/`) | Estándar de facto para DRF; genera el esquema desde serializadores explícitos |
| `cryptography` | `>=44,<52` | 51.0.1 | Fernet para `Integration.signing_secret` en reposo | El secreto de firma debe ser recuperable, así que no puede ser solo un hash; Fernet es cifrado autenticado |

Descartadas:
- `prometheus-client` (NFR-O5).
- `django-ratelimit`: el rate limiter propio de `resilience.py` ya existe.
- `requests`: se sigue usando `httpx`.

Dependencias de test: ninguna nueva. `pytest-django`, `hypothesis` y `coverage` ya están. El umbral por archivo lo aplica el script propio `scripts/coverage_gate.py`, que lee el `coverage json`.

## Frontend (U3; se anotan aquí para fijar compatibilidad)

| Paquete | Versión | Restricción comprobada |
|---|---|---|
| `react-router-dom` | `^6.30.6` | **v7 exige Node ≥ 20** (`engines`); el equipo local tiene Node 18.20.5. Se mantiene v6 (AD-04) |
| `@tanstack/react-query` | `^5.108` | peer `react ^18` ✔ |
| `lucide-react` | `^1.93` | peer `react ^16.5 … ^19` ✔; import por icono (tree-shaking) |

**CONSEQ**: no podrás actualizar a React Router 7 ni a Vite 6+/Vitest 4 (pendiente opcional ya registrado) sin subir Node local a ≥ 20.

## Configuración nueva (settings y `.env.example`)

| Variable | Por defecto | Notas |
|---|---|---|
| `FIELD_ENCRYPTION_KEY` | derivada de `SECRET_KEY` solo en local | obligatoria fuera de local |
| `INGEST_MAX_PENDING` | 1000 | load shedding |
| `INGEST_RATE` | `120/m` | por token |
| `INGEST_MAX_BYTES` | 65536 | |
| `SIGNATURE_WINDOW_S` | 300 | |
| `TOKEN_DEFAULT_DAYS` / `TOKEN_MAX_DAYS` | 90 / 365 | |
| `RETENTION_DAYS` | 30 | |
| `BULKHEAD_WUALA` / `_META` / `_SLACK` / `_CALLBACKS` / `_CALLBACKS_PER_INTEGRATION` | 10 / 10 / 2 / 20 / 4 | |
| `RATE_SLACK` / `RATE_META` | `1/s` / `20/s` | Wuala mantiene su configuración actual |
| `CALLBACK_ALLOW_HOSTS` | vacío | solo se respeta con `DJANGO_ENV=local` |
| `SLACK_ALERT_WEBHOOK_URL` | vacío | vacío = Slack apagado |
| `ALERT_SILENCE_S` | 300 | |
| `CELERY_TASK_ROUTES` | `ingest` / `callbacks` / `analytics` | en local, eager (sin efecto) |
