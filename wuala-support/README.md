# Wuala Support

Plataforma de soporte propia (reemplaza a Zendesk): chat en tiempo real entre wualers y agentes, bot con base de conocimiento, y **correcciones directas en la API de Wuala vía OpenAPI** después de validar cada caso contra las reglas de la base de conocimiento.

| Módulo | Ruta | Stack |
|---|---|---|
| Backend (agentes, bot, reglas, integraciones) | `backend/` | Django 5 · DRF · Channels (WebSocket) · Celery · RabbitMQ · Redis · Postgres |
| Widget del cliente | `apps/widget/` | React + Vite |
| Panel de agentes | `apps/agent-desk/` | React + Vite |
| SDK compartido (cliente WS, tipos) | `packages/support-sdk/` | TypeScript |

![Panel de agentes](docs/panel-agentes.png)

## Arranque rápido

```bash
cp .env.example .env
docker compose up --build
```

- Widget: http://localhost:5173 (página completa: `?mode=full`)
- Panel de agentes: http://localhost:5174 — `ana`, `carlos` (nivel 3), `laura` (nivel 2), contraseña `wuala1234`
- Admin (catálogo, artículos, **reglas**): http://localhost:8000/admin — `admin` / `wuala1234`
- RabbitMQ: http://localhost:15672 — `wuala` / `wuala`

> El compose es una **demo local** (`DJANGO_ENV=local`, credenciales conocidas). Para producción ver [Despliegue a producción](#despliegue-a-producción).

### Desarrollo local sin Docker

Requisitos: Python 3.12 y Node ≥ 18.18. Sin Redis, RabbitMQ ni Postgres: SQLite, canales en memoria y Celery en línea (perfil `.env.local.example`).

```bash
make dev-setup   # venv + deps (lock con hashes) + npm + migraciones + datos demo
make dev         # backend :8000 + widget :5173 + panel :5174
```

En Windows (PowerShell): `.\scripts\dev.ps1 setup` y luego `.\scripts\dev.ps1 run`.

## Arquitectura

```mermaid
flowchart LR
  W[Widget React] -- WebSocket /ws/chat --> API
  D[Panel agentes React] -- WebSocket /ws/agent + REST --> API
  API[Django ASGI\nChannels + DRF] <--> R[(Redis\ncapa de canales,\npresencia)]
  API --> PG[(Postgres)]
  API -- tareas --> MQ[[RabbitMQ]]
  MQ --> WK[Celery workers\ncolas: default · ai · integrations]
  WK --> PG
  WK -- eventos --> R
  WK -- OpenAPI --> WU[API Wuala]
  B[Celery beat] --> MQ
```

**Por qué así**
- **WebSocket solo para lo que es tiempo real**; nada lento corre en el socket. IA y llamadas a Wuala van a Celery (colas separadas `ai` e `integrations`, para que una API lenta no frene la asignación de casos).
- **Toda escritura pasa por `conversations/services.py`**: guarda en BD y publica el evento *después del commit*, así ningún cliente ve datos que luego se revierten.
- **Asignación segura con varias réplicas**: `SELECT … FOR UPDATE SKIP LOCKED`, por menor carga y respetando nivel, categorías y `max_concurrent` del agente.
- **Mensajes idempotentes** (`client_msg_id`): un reintento del cliente nunca duplica.
- **Reconexión sin pérdida**: el SDK reconecta con backoff y pide `?after=<último id>`.
- **Notas internas** viajan por un grupo solo de agentes; nunca llegan al cliente.
- **Presencia**: conteo de pestañas por agente en Redis; sin sockets durante el periodo de gracia → offline, y sus casos vuelven a la cola.

## El flujo del diagrama

`backend/apps/knowledge/engine.py` implementa el diagrama "Base de conocimiento nivel 1":

```
Bienvenida → Menú principal: 1 Técnica · 2 Operativa · 3 Legal · 4 Financiera · 5 Información
  → Tema
     ├─ Tema informativo: IA + base de conocimiento → respuesta
     └─ Tema operativo:   consulta Wuala → valida reglas → corrige / propone / responde / redirige
  → ¿Se solucionó?  SÍ → resuelto + CSAT
                    NO (1ª vez) → vuelve a la misma opción
                    NO (2ª vez) → escala a tercer nivel (agente humano)
```

En cualquier momento el usuario puede escribir "asesor" o "menú".

## Correcciones en Wuala (OpenAPI + reglas)

1. **Spec OpenAPI** (`WUALA_OPENAPI_SPEC`, por defecto `backend/apps/integrations/specs/wuala-openapi.yaml`). El cliente genérico llama cualquier operación por `operationId`. Endpoint nuevo en Wuala = actualizar el spec + crear la regla en el admin, sin tocar código.
2. **Datos a consultar** por tema (`Topic.facts`), p. ej. `getOrder` y `getGrillaManagement`.
3. **Reglas** (`CorrectionRule`, editables en el admin) en orden de prioridad. Gana la primera que cumpla todas sus condiciones:

```json
{"fact": "grilla.managed_by_wualer", "op": "eq", "value": true}
```
   Acciones: `api` (corrección), `reply`, `redirect` (otra opción del menú), `escalate`. Si la regla tiene `requires_approval`, la corrección queda **propuesta** y el agente la aprueba o rechaza con un clic en el panel.
4. **Auditoría**: cada corrección (`Correction`) guarda la regla, los datos validados, el endpoint, la respuesta y quién la aprobó. La línea de tiempo del caso muestra cada llamada a la API con su latencia.

Reglas que vienen cargadas (`python manage.py seed_support`):

| Tema | Regla | Acción |
|---|---|---|
| Cancelación de pedido | pedido no existe / ya cerrado | responder |
| | gestión del wualer en la grilla | `cancelOrder` **con aprobación** |
| | resto | `cancelOrder` automático |
| Cambio de franja | pedido no existe / misma franja | responder |
| | gestión del wualer en la grilla | `changeOrderSlot` **con aprobación** |
| | resto | `changeOrderSlot` automático |
| Finalización de pedido | novedad técnica | redirigir a Opción 1 (Técnica) |
| | fechas desactualizadas | `updateOrderDates` automático |
| | resto (estado manual) | `updateOrderStatus` **con aprobación** |

Con `INTEGRATIONS_MODE=mock` el mismo cliente OpenAPI habla con una API simulada (`mock_transport.py`). Pedidos de prueba: `WU-1235` cancelación automática · `WU-1234` requiere aprobación · `WT-5557` novedad técnica · `WU-5552` fechas desactualizadas · `X-1000` no existe · `ERR-1001` API caída (el caso escala).

Para producción: `INTEGRATIONS_MODE=live`, `WUALA_API_URL`, `WUALA_API_TOKEN` y el spec real. Los textos de los artículos son **borradores**: reemplázalos con las políticas reales en el admin.

## IA

`AI_PROVIDER=kb` responde con el artículo más relevante (gratis, determinista). `AI_PROVIDER=anthropic` + `ANTHROPIC_API_KEY` redacta la respuesta usando **solo** el artículo. Si la IA falla, responde con el artículo.

## Protocolo WebSocket

Comandos `{"type": …, "ref": n}` → confirmación `{"type":"ack","ref":n,"ok":true}`. Eventos `{"type": …, "data": …}`.

- **Cliente** `ws/chat/?token=…&after=…`: `message.send`, `typing`, `sync`, `ping`
- **Agente** `ws/agent/?token=<JWT>`: `conversation.subscribe|accept|resolve|transfer`, `message.send` (`internal` para notas), `correction.approve|reject`, `agent.status`, `typing`
- **Eventos**: `hello`, `message.new`, `conversation.updated|assigned|event`, `queue.changed`, `correction.updated`, `agent.status`, `typing`

## Resiliencia

- **Llamadas salientes** (API Wuala y LLM): timeout explícito, límite de tasa por proveedor (`WUALA_API_RATE`, `AI_RATE`), circuit breaker (`INTEGRATIONS_CB_*`) y reintentos con backoff + jitter **solo en lecturas** (respeta `Retry-After`, tope 5 s).
- **Correcciones idempotentes**: cada escritura lleva `Idempotency-Key` y se registra como `running` antes de llamar a la API. Si un reintento encuentra una corrección `running` (caída a mitad de la llamada), **no la repite**: la marca `failed` y escala a un humano para verificar.
- **Nunca se queda colgado**: si la IA o la operación fallan, se reintenta 2 veces y luego se escala. Si el broker está caído, el caso se escala al instante. Un barrido (beat, cada 30 s) escala lo que lleve más de `SUPPORT_STUCK_ESCALATE_SECONDS` (60 s) esperando.
- **Observabilidad**: logs JSON con `request_id` (cabecera `X-Request-ID`, propagado a Celery) y datos sensibles enmascarados. `GET /health/` (liveness) y `GET /api/health/ready/` (BD, caché y capa de canales → 200/503).

## Calidad

```bash
make test       # pytest (+ cobertura) y Vitest (100 % de ramas exigido en messages.ts y store.ts)
make lint       # ruff, eslint, prettier, tsc
make smoke      # E2E real: uvicorn + SQLite temporal; cliente y agentes por HTTP/WS (7 escenarios)
make gate       # puerta de arquitectura (infra/ci/architecture-gate.sh)
make lock       # regenera los locks universales con hashes (requiere `pip install uv`)
```

Postgres (valida bloqueos reales): `TEST_DATABASE_URL=postgres://… python -m pytest`.

CI (`.gitlab-ci.yml`): `lint` (incluye la puerta de arquitectura) → `test` (backend SQLite y Postgres, frontend, smoke E2E) → `build` → `security` (pip-audit, npm audit, SBOM CycloneDX).

## Despliegue a producción

Variables obligatorias (el backend **no arranca** sin ellas fuera de `DJANGO_ENV=local`):

| Variable | Valor |
|---|---|
| `DJANGO_ENV` | `production` (por defecto) |
| `DJANGO_SECRET_KEY` | aleatoria, ≥ 50 caracteres: `python -c "import secrets; print(secrets.token_urlsafe(64))"` |
| `DJANGO_ALLOWED_HOSTS` | hosts reales, sin `*` |
| `CORS_ALLOWED_ORIGINS`, `CSRF_TRUSTED_ORIGINS` | orígenes `https://` del widget y el panel |
| `DATABASE_URL`, `REDIS_URL`, `CELERY_BROKER_URL` | servicios gestionados |

Producción activa HTTPS forzado, HSTS (1 año; preload opcional con `DJANGO_HSTS_PRELOAD=1`), cookies seguras, CSP y **MFA (TOTP) obligatorio para el admin** (`ADMIN_REQUIRE_MFA`). `seed_support --demo` está bloqueado con `DJANGO_ENV=production`.

**Checklist de infraestructura** (fuera de este repositorio; responsabilidad de la plataforma):

- [ ] TLS 1.2+ en el balanceador; WebSocket (`/ws/`) con timeout de lectura ≥ 1 h.
- [ ] Postgres, Redis y RabbitMQ en red privada, cifrados en reposo y con credenciales propias (no las del compose).
- [ ] Logs de acceso del balanceador y retención de logs de la aplicación (≥ 90 días), con alertas sobre el logger `security`.
- [ ] Backups automáticos de Postgres con prueba de restauración.
- [ ] Secretos en un gestor de secretos (no en archivos `.env`).
- [ ] Alertas sobre `/api/health/ready/` y sobre casos escalados por «Servicio de procesamiento no disponible».
