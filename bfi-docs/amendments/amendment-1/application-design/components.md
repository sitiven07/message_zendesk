# Componentes: Amendment 1

Convenciones comunes:
- Cada app Django expone su API pública en `services.py` (la fachada). Las demás apps importan solo esa fachada, o modelos en modo lectura.
- Las vistas v1 viven en `api_v1.py` (vistas, serializadores simples y URLs) dentro de cada app.
- Las tareas viven en `tasks.py`, con el cuerpo en `dispatch.run_resilient`, y se encolan con `dispatch.safe_delay`.

Leyenda: 🆕 = nuevo · ➕ = ampliado · ＝ sin cambios funcionales.

## Backend

### Infraestructura transversal

**C-01 `config/` ➕**
- **Propósito**: settings, URLs y ASGI.
- **Responsabilidades**:
  - Montar `/api/v1/`, `/api/schema/`, `/api/docs/`, `/embed/` y `/hooks/`.
  - Configurar drf-spectacular.
  - Definir las colas Celery `ingest`, `callbacks` y `analytics`, más las entradas de beat (ETL 60 s).
  - Settings nuevos: `INGEST_*`, `CALLBACK_*`, `ALERT_*`, `META_*`, `WIDGET_ASSET_BASE` y `BULKHEAD_*`.
- **Interfaz**: `config/cache.py` 🆕 con `cached()`, el helper anti-estampida de FR-11.

**C-02 `conversations.realtime` ＝ / `conversations.dispatch` ➕**
- **Propósito**: módulos de infraestructura sin dependencias de dominio.
- **Responsabilidades**:
  - `dispatch` gana el registro `on_broker_down(hook)`, para que `alerts` se suscriba sin crear un ciclo.
  - `realtime` publica en `AGENTS_GROUP` los eventos aditivos `alert` y `metrics`.

**C-03 `integrations.resilience` ➕**
- **Propósito**: resiliencia saliente.
- **Responsabilidades**:
  - Se añade `Bulkhead(provider, limit)`, un semáforo en caché con TTL de seguridad.
  - Se añade `full_jitter(attempt, base, cap)`; `backoff_delay` pasa a usarlo.
  - `for_provider()` devuelve `(limiter, breaker, bulkhead)`.
  - Cuando un breaker se abre, se notifica por el hook `on_breaker_open`.

### Dominio

**C-04 `integrations` ➕ (tokens, ingesta y callbacks)**
- **Modelos**: `Integration`, `IntegrationToken` e `InboundRequest`.
- **Módulos**:
  - `tokens.py`: emitir, verificar, revocar y rotar.
  - `auth.py`: autenticación DRF `IntegrationTokenAuthentication` y permiso `HasScope`.
  - `signing.py`: HMAC y anti-replay.
  - `ingest.py`: pipeline de aceptación con load shedding.
  - `handlers.py`: registro de procesadores por `type`.
  - `callbacks.py`: entrega saliente segura frente a SSRF.
  - `api_v1.py`.
- **Interfaces**:
  - `POST /api/v1/hooks/inbound/`.
  - `GET /api/v1/hooks/requests/{id}/`.
  - CRUD `/api/v1/integrations/` y `/api/v1/integrations/{id}/tokens/`.

**C-05 `contracts` 🆕**
- **Modelos**: `Contract` y `ContractValidation`.
- **Módulos**:
  - `schema.py`: valida la entrada con `jsonschema` (Draft 2020-12).
  - `engine.py`: `ContractEngine` (lookups, hechos, precondiciones y acción). Reusa `integrations.rules.condition_ok/lookup/render` y el `OpenAPIClient`.
  - `seed.py`: carga `order.cancel` y `order.change_slot`.
  - `api_v1.py`.
- **Interfaces**:
  - `GET /api/v1/contracts/`.
  - `POST /api/v1/contracts/{key}/validate`.
  - `POST /api/v1/contracts/{key}/execute`.
  - CRUD para supervisores.

**C-06 `alerts` 🆕**
- **Modelo**: `Alert`.
- **Módulos**:
  - `services.py`: `raise_alert`, `ack` y `resolve`.
  - `notify.py`: difusión WS y Slack.
  - `apps.py`: en `ready()` se suscribe a `dispatch.on_broker_down` y a `resilience.on_breaker_open`.
- **Interfaces**: `GET /api/v1/alerts/` y `POST /api/v1/alerts/{id}/ack|resolve`.

**C-07 `omnichannel` 🆕**
- **Modelo**: `Channel`.
- **Módulos**:
  - `adapters/base.py`: `ChannelAdapter` (Protocol), `InboundMessage` y `OutboundMessage` (dataclasses inmutables con `slots`).
  - Adaptadores: `adapters/web.py`, `adapters/whatsapp.py` y `adapters/messenger.py`.
  - `registry.py`.
  - `services.py`: ingesta y entrega.
  - `apps.py`: en `ready()` registra el hook de salida en `conversations.services`.
- **Interfaces**:
  - `GET|POST /api/v1/channels/{kind}/webhook/`.
  - CRUD `/api/v1/channels/`.

**C-08 `widgets` 🆕**
- **Modelo**: `WidgetConfig`, con borrador y versión publicada.
- **Módulos**:
  - `schema.py`: saneo del tema y los textos.
  - `views.py`: `embed.js`, la página del iframe y la configuración pública.
  - `api_v1.py`: CRUD y publicación.
- **Interfaces**:
  - `/embed.js`.
  - `/embed/frame/{public_key}/`.
  - `GET /api/v1/widget/{public_key}/config` (con `ETag`).
  - CRUD `/api/v1/widgets/`.

**C-09 `analytics` 🆕**
- **Modelos**:
  - Dimensiones: `DimDate`, `DimChannel`, `DimAgent`, `DimTopic` e `DimIntegration`.
  - Hechos: `FactConversation`, `FactContractValidation` y `FactMessageDaily`.
  - Control: `EtlWatermark`.
- **Módulos**:
  - `etl.py`: un extractor y loader por hecho.
  - `queries.py`: KPIs y series.
  - `api_v1.py`.
- **Interfaces**:
  - `GET /api/v1/analytics/kpis`.
  - `GET /api/v1/analytics/series?metric=&bucket=`.

**C-10 `conversations` ➕**
- **Campos aditivos**:
  - `Conversation.channel` (FK nullable a `omnichannel.Channel`) y `external_thread_id`.
  - `origin` en la sesión del widget.
- **Responsabilidades**:
  - `services.register_outbound_hook(fn)`: tras el commit de un mensaje público del bot o del agente, invoca los hooks registrados.
  - `open_conversation(..., channel=None, external_thread_id="")`, con parámetros opcionales y compatible con lo actual.
- **Sin cambios** en el protocolo WS existente ni en los textos del bot.

**C-11 `knowledge` / `accounts` ＝**
- Sin cambios funcionales.
- La permisión de supervisor (`is_staff` o `is_supervisor`) se extrae a `accounts/permissions.py`, para reusarla en las vistas v1.

## Frontend

**C-12 `packages/support-sdk` ➕**
- **Añade**:
  - `v1.ts`: cliente tipado de la API v1 (fetch con reintentos para GET y JWT inyectable).
  - `embed-protocol.ts`: mensajes `postMessage` tipados con validador de origen.
  - Tipos nuevos: `Alert`, `Contract`, `ValidationResult`, `WidgetConfig`, `Channel`, `Integration`, `Kpis` y `SeriesPoint`.
- **Sin cambios**: el cliente WS actual (backoff con jitter ya existente).

**C-13 `apps/widget` ➕**
- **Modo embebido**: si recibe `?key=` o `?embed=1`, carga la configuración pública, aplica el tema con variables CSS y habla con `embed.js` por `postMessage` (`ready`, `resize`, `unread`, `close`).
- **Modo vista previa**: acepta `preview:config` solo desde el origen de la consola.
- El modo actual (`?mode=full`) se mantiene.

**C-14 `embed.js` 🆕**
- **Ubicación**: `backend/apps/widgets/static/widgets/embed.js`. Vanilla JS, menos de 5 KB, probado con Vitest y jsdom.
- **Responsabilidades**: lanzador flotante, creación del iframe con `sandbox`, validación del origen en `postMessage`, persistencia de abierto/cerrado y contador de no leídos.

**C-15 `apps/agent-desk` → Consola ➕**
- **Estructura**:
  - `src/app/`: shell, router, `QueryClient`, tema, conexión WS y almacén de alertas.
  - `src/ui/`: kit propio con Button, Card, Badge, Table, Drawer, Toast, Field, Tabs, `VirtualList`, Sparkline, AreaChart, BarChart y Kpi.
  - `src/features/<sección>/`: cada sección con su `api.ts` (queries y mutations), sus componentes y su página.
    - Secciones: `home`, `conversations` (el panel actual migrado), `integrations`, `contracts`, `channels`, `widget-editor`, `alerts` y `knowledge`.
- **Responsabilidades**: navegación lateral con iconos, rutas diferidas, estado de servidor cacheado por clave y eventos WS (`alert`, `metrics`) que invalidan las queries correspondientes.
