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

## Plataforma de integración (API v1)

Wuala, Slack o cualquier herramienta se conectan con un **token Bearer** y un **webhook firmado**. Todo vive bajo `/api/v1/` (la API anterior no cambia). Documentación interactiva: `GET /api/docs/` (Swagger) y `GET /api/schema/` (OpenAPI 3; en producción solo staff).

### Integraciones y tokens (supervisores)

```bash
# 1. Crear la integración (devuelve signing_secret UNA sola vez)
curl -X POST $API/api/v1/integrations/ -H "Authorization: Bearer $JWT" \
  -H "Content-Type: application/json" -d '{"name":"wuala-core","kind":"wuala","require_signature":true}'
# 2. Emitir un token con scopes (devuelve el token UNA sola vez; vence en 90 días, máximo 365)
curl -X POST $API/api/v1/integrations/1/tokens/ -H "Authorization: Bearer $JWT" \
  -H "Content-Type: application/json" -d '{"scopes":["hooks:write","requests:read","contracts:validate"]}'
```

- **Formato**: `wst_<prefijo8>_<secreto>`. Solo se guarda el hash SHA-256; logs y admin muestran `wst_<prefijo>***`.
- **Scopes**: `hooks:write`, `requests:read`, `contracts:validate`, `contracts:execute`.
- **Ciclo de vida**: `POST …/tokens/{id}/rotate` crea uno nuevo y deja el anterior válido 24 h. `POST …/tokens/{id}/revoke` lo invalida al instante. `POST /api/v1/integrations/{id}/signing-secret` rota el secreto de firma.

### Webhook de entrada

`POST /api/v1/hooks/inbound/` con `Authorization: Bearer wst_…` y `Idempotency-Key` (1 a 120 caracteres `[A-Za-z0-9._:-]`). Responde `202 {request_id, status, status_url}`; si la clave se repite, `200` con el mismo `request_id`.

| `type` | `data` | Resultado |
|---|---|---|
| `contract.validate` | `contract`, `input` | validación sin ejecutar (scope `contracts:validate`) |
| `contract.execute` | `contract`, `input`, `conversation_id?` | valida y ejecuta, o deja la corrección para aprobar (scope `contracts:execute`) |
| `conversation.open` | `customer{name,email?,phone?,external_id?}`, `message`, `priority?` | caso directo a la cola humana (sin bot) |
| `note.create` | `conversation_id`, `body` | nota interna |
| `alert.raise` | `kind`, `severity`, `message`, `data?` | alerta `external.<kind>` |

Orden de validación (del más barato al más caro): `401` token → `403` scope → `429` rate (120/min por token) → `503` saturación (más de 1000 pendientes, `Retry-After: 30`) → `413` más de 64 KB → `401` firma → `400` clave → `422` sobre → `409` clave usada con otro `type`. La petición **no** hace llamadas externas: el trabajo va a la cola `ingest` y el estado se consulta en `GET /api/v1/hooks/requests/{request_id}/` (scope `requests:read`). Si se envía `callback_url`, el resultado llega por POST firmado (cabeceras `X-WS-Timestamp`, `X-WS-Signature`, `X-WS-Request-Id`; 5 intentos con full jitter; solo `https` y destinos públicos, con defensa SSRF).

**Firma** (obligatoria si `require_signature`; si se envía, siempre se verifica): `X-WS-Timestamp: <unix>` y `X-WS-Signature: sha256=<hex>` sobre `HMAC-SHA256(secret, f"{ts}." + cuerpo)`. Ventana de ±300 s; una firma repetida → `401 replayed`.

```python
import hashlib, hmac, json, time, uuid, httpx

body = json.dumps({"type": "contract.validate",
                   "data": {"contract": "order.cancel", "input": {"order_id": "A1235"}}}).encode()
ts = int(time.time())
sig = "sha256=" + hmac.new(SECRET.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()
r = httpx.post(f"{API}/api/v1/hooks/inbound/", content=body, timeout=5, headers={
    "Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json",
    "Idempotency-Key": str(uuid.uuid4()), "X-WS-Timestamp": str(ts), "X-WS-Signature": sig})
print(r.status_code, r.json())   # 202 {"request_id": …, "status": "accepted", "status_url": …}
```

### Contratos de validación

Un contrato declara `input_schema` (JSON Schema), lecturas GET a Wuala (`lookups`), **todas** las precondiciones a evaluar (cada una con `code` y `message`) y una acción opcional. Vienen dos de serie:

- **`order.cancel`**: cancela con aprobación de un agente. Se crea el caso y una corrección `proposed` de nivel 2; al aprobarla se ejecuta y se completa el webhook.
- **`order.change_slot`**: cambia la franja sin aprobación, con ejecución directa e idempotente.

Endpoints (JWT de agente o token con scope):

- `GET /api/v1/contracts/`: catálogo, con caché y `ETag`/`304`.
- `POST /api/v1/contracts/{key}/validate`: presupuesto de 5 s; si se excede responde `202 pending` y sigue en la cola.
- `POST /api/v1/contracts/{key}/execute`: exige `Idempotency-Key`.
- `GET /api/v1/contracts/validations/{id}/`: consulta una validación.

Para publicar una versión nueva (supervisor), `POST /api/v1/contracts/`. La definición se valida contra el spec OpenAPI de Wuala y la versión anterior queda deshabilitada.

### Alertas y operación

- **Alertas automáticas**: `circuit.open`, `broker.down`, `ingest.shedding` y `conversations.stuck` se resuelven solas. Además, `contract.error`, `contract.execution_failed` y `callback.exhausted`.
- **Deduplicación**: se agrupan por huella con un contador.
- **Avisos**: llegan por WebSocket (evento `alert`) y por Slack si `SLACK_ALERT_WEBHOOK_URL` está definida, como máximo uno cada 5 min por alerta.
- **API**: `GET /api/v1/alerts/`, `POST /api/v1/alerts/{id}/ack|resolve` y `GET /api/v1/ops/metrics` (contadores y p50/p95 de la última hora).
- **Retención** (tarea diaria): borra el contenido de los pedidos con más de 30 días y las alertas resueltas con más de 90.
- **Reprocesar** un pedido `failed`: `python manage.py reprocess_inbound <request_id>`.

Producción: `FIELD_ENCRYPTION_KEY` (Fernet; cifra los secretos de firma en reposo) es **obligatoria**. El worker debe escuchar `-Q default,ai,integrations,ingest,callbacks`.

## Omnicanal y widget instalable (U2)

Un mismo bot y una misma consola atienden tres canales: el **widget web** (iframe instalable), **WhatsApp Cloud API** y **Facebook Messenger**. Cada conversación queda ligada a su canal y a su hilo (`external_thread_id`), y las respuestas de agentes y del bot vuelven por el canal de origen.

### Widget instalable (iframe)

1. Un supervisor crea el widget (`POST /api/v1/widgets/`) con un borrador: tema, textos, avatar y `allowed_origins` (orígenes exactos o `https://*.dominio`).
2. Publica (`POST /api/v1/widgets/{id}/publish`). Cada publicación crea una versión con historial y se puede revertir con `POST …/rollback` `{"version": n}`.
3. Pega el snippet que devuelve la API (campo `snippet`) en el sitio:

```html
<script src="https://widget.tu-dominio.com/embed.js" data-widget="wk_xxxxxxxxxxxxxxxx" async></script>
```

- `embed.js` (< 5 KB) dibuja el lanzador en un shadow root cerrado y carga el iframe `/embed/frame/<clave>/` solo al abrirlo. El frame lo genera el backend con `Content-Security-Policy: frame-ancestors <orígenes publicados>`, así que **solo los sitios publicados pueden incrustarlo**.
- API de la página: `WualaSupport.open()`, `close()`, `on(evento, fn)` e `identify({name, email, external_id})`. Los datos identificados se marcan como **no verificados**.
- El tema es cerrado: los colores se validan con contraste WCAG AA y el texto sobre el color primario se calcula solo.
- `GET /api/v1/widget/{clave}/config` es público y cacheable (ETag, 60 s). Nunca expone los orígenes.
- El widget sin clave (`:5173/`) sigue funcionando igual que antes.

### WhatsApp y Messenger

1. Crea el canal (`POST /api/v1/channels/`) con `kind` (`whatsapp` o `messenger`), `external_id` (phone_number_id o page_id) y los **nombres** de las variables de entorno que guardan sus secretos: `token_env`, `app_secret_env` y `verify_token_env`. Los valores nunca se guardan en la base de datos.
2. En Meta, configura el webhook `https://api.tu-dominio.com/api/v1/channels/{whatsapp|messenger}/webhook/` con el verify token. Cada POST se valida con `X-Hub-Signature-256` (HMAC del app secret).
3. La ingesta solo valida, deduplica y encola (cola `ingest`, sin I/O externo). El envío va por la cola `integrations` con rate limit, circuit breaker, bulkhead (`RATE_META`, `BULKHEAD_META`) y 5 reintentos con jitter.

Reglas operativas:
- **Opciones del bot**: en WhatsApp, hasta 3 → botones, de 4 a 10 → lista y más de 10 → texto numerado. En Messenger, hasta 13 respuestas rápidas.
- **Adjuntos**: se registran como mensaje descriptivo y el bot pide texto.
- **Ventana de 24 h** cerrada: la entrega queda `blocked_window` y el agente recibe una nota interna.
- **Estados de entrega**: los acuses (`sent → delivered → read`) son monótonos y se ven en la consola (`GET /api/v1/conversations/{id}/deliveries`).
- **Alertas**: `channel.delivery_failed` (reintentos agotados), `channel.misconfigured` (credenciales o permisos; se resuelve sola con el siguiente envío correcto) y `channel.signature_invalid`.
- **Contrapresión**: más de `CHANNELS_INBOUND_MAX_PENDING` eventos pendientes → 503 con `Retry-After` (Meta reintenta).

Variables: `META_GRAPH_BASE`, `CHANNELS_*` (timeouts, reintentos, ventana, límites), `RATE_META`, `BULKHEAD_META`, `WIDGET_PUBLIC_URL` (origen del widget; la sesión con clave exige ese `Origin`) y `CONSOLE_ORIGIN` (vista previa). En local, `CHANNELS_MOCK_TRANSPORT=1` simula la Graph API; está **prohibido en producción**.

## IA

`AI_PROVIDER=kb` responde con el artículo más relevante (gratis, determinista). `AI_PROVIDER=anthropic` + `ANTHROPIC_API_KEY` redacta la respuesta usando **solo** el artículo. Si la IA falla, responde con el artículo.

## Protocolo WebSocket

Comandos `{"type": …, "ref": n}` → confirmación `{"type":"ack","ref":n,"ok":true}`. Eventos `{"type": …, "data": …}`.

- **Cliente** `ws/chat/?token=…&after=…`: `message.send`, `typing`, `sync`, `ping`
- **Agente** `ws/agent/?token=<JWT>`: `conversation.subscribe|accept|resolve|transfer`, `message.send` (`internal` para notas), `correction.approve|reject`, `agent.status`, `typing`
- **Eventos**: `hello`, `message.new`, `conversation.updated|assigned|event`, `queue.changed`, `correction.updated`, `agent.status`, `typing`, `alert` (agentes)

## Resiliencia

- **Llamadas salientes** (API Wuala y LLM): timeout explícito, límite de tasa por proveedor (`WUALA_API_RATE`, `AI_RATE`), circuit breaker (`INTEGRATIONS_CB_*`) y reintentos con backoff + jitter **solo en lecturas** (respeta `Retry-After`, tope 5 s).
- **Correcciones idempotentes**: cada escritura lleva `Idempotency-Key` y se registra como `running` antes de llamar a la API. Si un reintento encuentra una corrección `running` (caída a mitad de la llamada), **no la repite**: la marca `failed` y escala a un humano para verificar.
- **Nunca se queda colgado**: si la IA o la operación fallan, se reintenta 2 veces y luego se escala. Si el broker está caído, el caso se escala al instante. Un barrido (beat, cada 30 s) escala lo que lleve más de `SUPPORT_STUCK_ESCALATE_SECONDS` (60 s) esperando.
- **Observabilidad**: logs JSON con `request_id` (cabecera `X-Request-ID`, propagado a Celery) y datos sensibles enmascarados. `GET /health/` (liveness) y `GET /api/health/ready/` (BD, caché y capa de canales → 200/503).

## Calidad

```bash
make test       # pytest (+ cobertura) y Vitest (100 % de ramas exigido en messages.ts, store.ts, theme.ts y embedBridge.ts)
make lint       # ruff, eslint, prettier, tsc
make smoke      # E2E real: uvicorn + SQLite temporal; cliente, agentes e integraciones por HTTP/WS (19 escenarios)
make gate       # puerta de arquitectura (infra/ci/architecture-gate.sh)
make cov-gate   # cobertura por archivo crítico (tras make test-backend)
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
| `FIELD_ENCRYPTION_KEY` | clave Fernet (varias separadas por coma para rotar): `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |

Producción activa HTTPS forzado, HSTS (1 año; preload opcional con `DJANGO_HSTS_PRELOAD=1`), cookies seguras, CSP y **MFA (TOTP) obligatorio para el admin** (`ADMIN_REQUIRE_MFA`). `seed_support --demo` está bloqueado con `DJANGO_ENV=production`.

**Checklist de infraestructura** (fuera de este repositorio; responsabilidad de la plataforma):

- [ ] TLS 1.2+ en el balanceador; WebSocket (`/ws/`) con timeout de lectura ≥ 1 h.
- [ ] Postgres, Redis y RabbitMQ en red privada, cifrados en reposo y con credenciales propias (no las del compose).
- [ ] Logs de acceso del balanceador y retención de logs de la aplicación (≥ 90 días), con alertas sobre el logger `security`.
- [ ] Backups automáticos de Postgres con prueba de restauración.
- [ ] Secretos en un gestor de secretos (no en archivos `.env`).
- [ ] Alertas sobre `/api/health/ready/` y sobre casos escalados por «Servicio de procesamiento no disponible».
