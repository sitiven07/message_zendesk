# Plan de Code Generation: U2 Omnicanal e iframe instalable

> **Este plan es la única fuente de verdad de la generación de U2.** Se ejecuta paso a paso y cada casilla se marca al terminar. El código vive en `wuala-support/` (brownfield, se modifica en su sitio) y nunca en `bfi-docs/`.

## Contexto de la unidad
- **Requisitos**: FR-07 (omnicanal), FR-08 (iframe instalable), SEC-A1-04 (orígenes y clickjacking), SEC-A1-05 (firma de Meta y secretos), y NFR-R1/R2 heredadas de U1.
- **Diseño**: `u2-omnicanal-iframe/functional-design/` (FD-U2 Q1..Q15 = A). Las NFR y los patrones son los de U1; no hay Infrastructure Design (no hay infraestructura nueva).
- **Depende de U1**:
  - `resilience.for_provider` y `guarded_call`;
  - `dispatch.safe_delay` y `run_resilient`;
  - `alerts.services.raise_alert` y `resolve_condition`;
  - `config.cache.cached` y `etag_for`;
  - `config.api_errors`;
  - el patrón de bandeja transaccional (`claim` con `skip_locked`);
  - `ingest.check_capacity` (histéresis).
- **Entidades propias**: `Channel`, `ChannelInbound`, `OutboundDelivery`, `WidgetConfig` y `WidgetVersion`, más los campos aditivos `Conversation.channel` y `external_thread_id`.
- **Interfaces que se congelan al cerrar U2** (las consume U3):
  - `/api/v1/channels/`;
  - `/api/v1/widgets/`, con `publish`, `rollback` y `versions`;
  - `/api/v1/widget/{key}/config`;
  - el evento WS `delivery.updated`;
  - el protocolo `postMessage` v1;
  - la API JS `window.WualaSupport`.
- **Compatibilidad (P10)**: el widget sin clave, `?mode=full`, el protocolo WS, la API actual y los textos del bot no cambian. Los 336 tests de pytest, los 57 de Vitest, los 13 escenarios del smoke y los 21 de BT-SMOKE siguen en verde.

## Ajustes técnicos al diseño funcional (se reflejan en `code-summary.md`)
1. **El iframe se sirve desde el origen del widget, no desde el backend.**
   - La página `/embed/frame/<key>/` la genera Django (para poder enviar el `frame-ancestors` dinámico), pero se publica **a través del origen del widget**: nginx en compose y el proxy de Vite en dev envían `/embed/` al backend, igual que hoy `/api` y `/ws`.
   - Así el HTML carga `/assets/widget-embed.js` (o `/src/embed-main.tsx` en dev) **del mismo origen**, sin CORS de activos.
   - `embed.js` vive en `apps/widget/public/embed.js`, que se sirve en `/embed.js` del mismo origen. Antes estaba previsto en `backend/apps/widgets/static/`.
2. **Comprobación de origen en la sesión (BR-WG-06).**
   - La petición de sesión la hace el iframe, así que su `Origin` es el del widget, no el de la página anfitriona.
   - La verificación queda así:
     1. El `Origin` debe ser el del widget (`WIDGET_PUBLIC_URL`).
     2. El campo `host_origin` que envía el iframe (`location.ancestorOrigins[0]`, o el origen de `document.referrer`) debe estar entre los orígenes publicados. Si no, 403 `origin_not_allowed`.
   - La barrera fuerte es `frame-ancestors`, que hace cumplir el navegador. La comprobación de la sesión es una defensa adicional.
   - La página del iframe cargada fuera de un iframe (sin `preview`) muestra «Este chat solo funciona instalado en un sitio autorizado».
3. **Modo de prueba de Meta.** Con `CHANNELS_MOCK_TRANSPORT=true` (prohibido si `DJANGO_ENV=production`), los adaptadores usan un `httpx.MockTransport` que registra los envíos. Es el mismo patrón que `integrations/mock_transport.py` y permite pruebas y smoke sin Meta real.

## Pasos

### A. Configuración y núcleo de conversaciones
- [x] **Paso 1**: `config/settings.py`:
  - Apps `apps.omnichannel` y `apps.widgets`.
  - Bloque `CHANNELS_PLATFORM`:
    - `META_GRAPH_BASE` (`https://graph.facebook.com/v21.0`) y `META_TIMEOUT` (connect 3 s, read 10 s);
    - `WINDOW_HOURS=24` y `MAX_SEND_RETRIES=5`;
    - `INBOUND_MAX_PENDING=1000` y `INBOUND_BODY_MAX=262144`;
    - `CHANNELS_MOCK_TRANSPORT`.
  - `WIDGET_PUBLIC_URL`, `WIDGET_DEV_SERVER` y `CONSOLE_ORIGIN`.
  - Proveedor `meta`: 20/s y bulkhead de 10.
  - `CELERY_TASK_ROUTES` con nombres exactos:
    - `process_channel_inbound` y `requeue_stale_channel_inbound` → `ingest`;
    - `deliver_message` → `callbacks`;
    - `purge_channel_data` → `default`.
  - Beat: reencolado cada 60 s y purga diaria.
  - Validación: `CHANNELS_MOCK_TRANSPORT` es incompatible con producción.
  - `.env.example` y `.env.local.example` con las variables nuevas. Los comentarios van en su propia línea (regla de U1).
- [x] **Paso 2**: `apps/conversations` (aditivo):
  - Migración `0002`: `Conversation.channel` (FK null `omnichannel.Channel`, SET_NULL) y `external_thread_id`, con el índice `(channel, external_thread_id, status)`.
  - En `services.py`:
    - `open_conversation(..., channel=None, external_thread_id="", customer=None)`, que reutiliza el cliente si se pasa.
    - `find_thread_conversation(channel, thread_id)` (BR-IN-07).
    - `on_public_message(hook)`: registro de hooks invocados `on_commit` para los mensajes **nuevos** públicos del bot y del agente.
    - `update_customer_identity(conv, name, email, external_id)` (BR-WG-07).
  - `conversation_dict` expone `channel` (`{id, kind, name}` o `null`), de forma aditiva.
- [x] **Paso 3**: tests en `tests/test_conversations_u2.py`:
  - el hook se dispara solo para mensajes públicos nuevos del bot o del agente (no en reintentos, ni en notas, ni en mensajes del cliente);
  - `find_thread_conversation` con abierta, en CSAT y cerrada;
  - reutilización de cliente;
  - identidad no verificada;
  - P10: `open_conversation` sin argumentos nuevos se comporta igual.

### B. Omnicanal (`apps/omnichannel`)
- [x] **Paso 4**: `models.py`, con la migración `0001` y el admin, que muestra si cada variable de entorno está presente, nunca su valor:
  - `Channel`, con `UniqueConstraint` condicional por `(kind, external_id)`;
  - `ChannelInbound`, con `UniqueConstraint(channel, external_id)` y el índice `(status, received_at)`;
  - `OutboundDelivery`, con índice único condicional por `external_id`.
- [x] **Paso 5**: `adapters/`:
  - `base.py`: Protocol, `InboundEvent`, `OutboundPayload` y `SendResult`, más las funciones puras `layout(kind, n)`, `split_text(text, max)` y `next_status(actual, nuevo)`.
  - `whatsapp.py` y `messenger.py`: `parse` (texto, interactivos, no texto y acuses), `verify_signature` (`compare_digest`), `render` (botones, lista, respuestas rápidas o numerado, prefijo de autor, partición), `send` (`guarded_call` y `timeout=` explícito) y `classify_error`.
  - `mock.py`: el transporte simulado.
  - Registro `ADAPTERS`.
- [x] **Paso 6**: `ingest.py` (sin I/O externo; AGATE-16):
  - `verify_challenge`;
  - `read_body` (≤ 256 KB);
  - `route_channels` (ids de entrada → canales activos);
  - `check_signature` (alerta `channel.signature_invalid` deduplicada);
  - `accept` (`bulk_create(ignore_conflicts=True)` y `schedule` `on_commit`);
  - `check_capacity`, reutilizando la histéresis de U1 con `source=channels`.
- [x] **Paso 7**: `inbound.py` y `tasks.py`:
  - `process(inbound_id)`: `claim`, luego mensaje (hilo, cliente, texto, interactivo o no texto, con la respuesta del bot si corresponde) o acuse (`apply_status`), y al final `done`/`failed`.
  - Tareas `process_channel_inbound`, `requeue_stale_channel_inbound` y `purge_channel_data`, con `max_retries` y docstring de idempotencia.
- [x] **Paso 8**: `outbound.py`:
  - `on_message` (hook): crea la `OutboundDelivery` y llama a `safe_delay`.
  - `deliver(conversation_id)`: candado por conversación, la entrega más antigua, ventana de 24 h, `render` y `send`, y clasificación del fallo (reintento con full jitter, `failed` con nota y alerta, o `failed` sin alerta).
  - `apply_status`: monótono, publica `delivery.updated` por WS al grupo de staff.
  - `channel.misconfigured` se auto-resuelve tras un envío exitoso.
  - Tarea `deliver_message`.
- [x] **Paso 9**: `services.py` (fachada), `apps.py` (`ready` registra el hook) y `api_v1.py`:
  - `GET` y `POST /api/v1/channels/{kind}/webhook/`;
  - `GET` y `POST /api/v1/channels/` y `GET` y `PATCH /api/v1/channels/{id}/`, solo para supervisores, con `*_env_present`.
  - OpenAPI documentado; el webhook de Meta queda excluido del esquema de auth por token.
- [x] **Paso 10**: tests:
  - `tests/test_omnichannel_adapters.py`: parse por tipo, firma válida, inválida y ausente, `render` por número de opciones y canal, prefijo y partición. PBT de `layout`, `split_text` (ida y vuelta, cada parte ≤ máximo) y `next_status` (monótono y absorbente).
  - `tests/test_omnichannel_inbound.py`:
    - verificación del webhook (correcta, token incorrecto, tipo no soportado);
    - 401 por firma;
    - 413 y 503 con `Retry-After`;
    - ids desconocidos → 200 `ignored`;
    - deduplicación de reenvíos;
    - hilo abierto, en CSAT o nuevo;
    - mensaje no textual y respuesta del bot;
    - interactivo → `value`;
    - reencolado de huérfanos;
    - purga;
    - número de consultas acotado.
  - `tests/test_omnichannel_outbound.py`:
    - solo mensajes públicos del bot o del agente de canales externos;
    - orden por conversación;
    - ventana de 24 h → `blocked_window` con nota;
    - fallo transitorio, con reintentos y alerta warning;
    - fallo permanente, con alerta critical que se auto-resuelve;
    - destinatario inválido;
    - breaker abierto;
    - variable de entorno faltante;
    - acuses monótonos y evento WS;
    - API de canales (permisos y sin secretos).

### C. Widgets (`apps/widgets`)
- [x] **Paso 11**: `models.py` (`WidgetConfig`, `WidgetVersion`), migración `0001` y admin. `schema.py` con funciones puras:
  - `contrast_ratio`, `on_color`;
  - `normalize_origin`, `origin_matches`;
  - `validate_config(draft, env)`, que devuelve errores por campo (BR-WG-01/02).
- [x] **Paso 12**: `services.py`:
  - `create` (crea también el `Channel` web);
  - `save_draft`, `publish` (con `origins_required`) y `rollback`;
  - `public_config`, con `cached()`, ETag sobre la versión e invalidación al publicar;
  - `origin_allowed` y `frame_ancestors(widget, preview)`.
- [x] **Paso 13**: vistas:
  - `GET /api/v1/widget/{key}/config`: CORS por widget, `Vary: Origin`, 304 y `max-age=60`.
  - `GET /embed/frame/{key}/`: plantilla con `json_script`, CSP con `frame-ancestors`, `default-src 'self'` y `connect-src` de la API y el WS; 404 con `frame-ancestors 'none'`.
  - En dev, con `WIDGET_DEV_SERVER`, la plantilla carga `@vite/client`, el preámbulo de React y `/src/embed-main.tsx`. En build, `/assets/widget-embed.js` y su CSS.
  - Para supervisores:
    - `GET` y `POST /api/v1/widgets/`;
    - `GET` y `PATCH /api/v1/widgets/{id}/` (borrador);
    - `POST /api/v1/widgets/{id}/publish` y `/rollback`;
    - `GET /api/v1/widgets/{id}/versions`.
- [x] **Paso 14**: `conversations/views.py` (aditivo):
  - `widget_session` acepta `widget_key` y `host_origin` (ajuste 2): asigna el canal y el contexto, o devuelve 403 `origin_not_allowed` o 404 `widget_not_found`.
  - Nuevo `PATCH /api/widget/customer/` (`identify`, con el token del widget).
  - Sin `widget_key`, todo es idéntico a hoy.
- [x] **Paso 15**: tests:
  - `tests/test_widgets_schema.py`: tipos, claves desconocidas, rechazo de `<`/`>`, contraste AA, `avatar_url`, orígenes y comodines. PBT: contraste simétrico y en el rango [1, 21]; un origen fuera de la lista nunca coincide; `*.d.tld` no acepta `d.tld` ni `xd.tld`.
  - `tests/test_widgets_api.py`:
    - creación, borrador, `publish` con y sin orígenes, versión e historial, `rollback`;
    - configuración pública: solo lo publicado, sin orígenes, ETag y 304, CORS reflejado o no, 404;
    - CSP del frame, `preview` y 404;
    - sesión con clave: origen correcto, origen no permitido e `Origin` ajeno;
    - `identify` validado y no verificado;
    - P10: sesión sin clave intacta;
    - permisos de supervisor.

### D. Frontend
- [x] **Paso 16**: `apps/widget/public/embed.js`: IIFE sin dependencias con `boot`, `loadConfig`, `Launcher` (Shadow DOM cerrado, SVG en línea, insignia), `Frame` (diferido, `sandbox`, pantalla completa por debajo de 640 px), `bridge` (validación de `origin` y `source`), `window.WualaSupport` (`open`, `close`, `identify` en cola, `on`), `Esc` y gestión del foco.
- [x] **Paso 17**: widget, en modo clave:
  - `src/theme.ts`: variables CSS y tema por defecto.
  - `src/embedBridge.ts`: `ready`, `unread`, `close`, `resize`, aceptación de `open`/`identify`/`preview:config` con validación de origen, sin `"*"`.
  - `src/embed-main.tsx`: lee la configuración de `json_script` y monta `App` en modo clave.
  - `session.ts`: acepta `widgetKey` y `hostOrigin`, con `resume` por clave.
  - `App.tsx`: título y saludo, botón de cerrar.
  - `vite.config.ts`: segunda entrada con nombre estable `widget-embed`, y proxy `/embed` → backend.
  - `nginx.conf`: `location /embed/` → backend; `/assets/widget-embed.*` con `no-cache`; `/embed.js` con `max-age=300`.
- [x] **Paso 18**: Vitest:
  - `apps/widget/src/embed.test.ts` (carga `public/embed.js` en jsdom): clave inválida, doble carga, iframe diferido, rechazo por origen o fuente, cola de `identify`, móvil, persistencia y tamaño ≤ 5 KB sin comentarios ni espacios;
  - `theme.test.ts`;
  - `embedBridge.test.ts`.

  Umbral del 100 % de ramas para `theme.ts` y `embedBridge.ts` (FE-QA-06).

### E. Calidad, smoke y documentación
- [x] **Paso 19**: `infra/ci/architecture-gate.sh`:
  - INT-OUT incluye `omnichannel/adapters/*.py` (`timeout=` y resiliencia);
  - AGATE-16 incluye `omnichannel/ingest.py`;
  - fachadas de `omnichannel` y `widgets` en AGATE-15;
  - AGATE-17 cubre las nuevas tareas.

  `scripts/coverage_gate.py` con umbrales para los módulos nuevos (≥ 90 % en servicios, adaptadores, esquema e ingesta).
- [x] **Paso 20**: `scripts/smoke_e2e.py`, escenarios 14 a 19:
  - 14: verificación de Meta;
  - 15: WhatsApp firmado → bot → respuesta entregada por el transporte simulado (botones);
  - 16: acuse `read`;
  - 17: ventana de 24 h;
  - 18: widget publicado → configuración con ETag/304 → frame con CSP;
  - 19: sesión con origen no permitido → 403.

  `scripts/bt_smoke.py`: `/embed.js`, configuración pública y frame (estado, contenido y CSP).
- [x] **Paso 21**: documentación:
  - `README.md`, sección «Omnicanal y widget instalable»: snippet, configuración de Meta, variables y operación.
  - `CLAUDE.md`: conteos y comandos.
  - `bfi-docs/construction/u2-omnicanal-iframe/code/code-summary.md`: archivos, desviaciones, CONSEQ y cumplimiento.
- [x] **Paso 22**: ritual de cierre:
  - pytest (SQLite y Postgres/Redis en Docker) y `cov-gate`;
  - ruff y ruff format;
  - `check`, `makemigrations --check` y spectacular `--validate --fail-on-warn`;
  - Vitest, eslint, prettier, tsc y build;
  - AGATE;
  - `smoke_e2e`;
  - entrada en `audit.md`.

## CONSEQ (se anuncia en la puerta)
- Las credenciales en variables de entorno implican que **no podrás cambiar un token de Meta sin reiniciar** backend y worker con la variable nueva.
- Sin plantillas de WhatsApp, **no podrás escribirle a un cliente pasadas 24 h** desde su último mensaje, hasta que él escriba de nuevo.
- Con el iframe servido desde el origen del widget, **no podrás publicar el widget sin que nginx (o el proxy de Vite) reenvíe `/embed/` y `/api/` al backend**. Ya lo hace en compose y en dev.
- Sin descarga de archivos, **no podrás ver en el panel la foto o el audio que envió el cliente**, solo el aviso con su id.
- Con la identidad no firmada, **no podrás confiar en el nombre o el email que pase la página**: se muestran como no verificados.
- La FK `Conversation.channel` hace que **no podrás borrar un canal con conversaciones**. Se desactiva con `is_active` (PROTECT en las entregas; SET_NULL en las conversaciones solo si se fuerza desde el admin).

## Trazabilidad
| Requisito | Pasos |
|---|---|
| FR-07 | 2–10, 20 |
| FR-08 | 11–18, 20 |
| SEC-A1-04 | 11–15, 16–18 |
| SEC-A1-05 | 1, 4–6, 9–10 |
| NFR-R1/R2 | 6–8, 19–20 |
| P10 | 2–3, 14–15, 17, 22 |
