# Requisitos: Amendment 1 (plataforma de integración, omnicanal y consola)

**Origen**: `amendment-1-questions.md`. Q1 a Q14 respondidas con A, la opción recomendada en todas.
**Tipo**: brownfield, cambio de alcance post-entrega (MANT-02).
**Profundidad**: completa (varios módulos nuevos, seguridad de entrada externa y datos analíticos).

## 1. Decisiones vigentes

| Id | Decisión |
|---|---|
| A1-D1 | Los contratos viven en wuala-support (JSON Schema más precondiciones). Wuala se consulta solo por lecturas OpenAPI. Wuala no requiere cambios. |
| A1-D2 | Catálogo inicial: `order.cancel` y `order.change_slot`. Los contratos nuevos se crean por configuración, sin código. |
| A1-D3 | Token Bearer por integración (hash, scopes, expiración y revocación; se muestra una sola vez). HMAC del cuerpo opcional, con anti-replay. |
| A1-D4 | Webhook asíncrono: 202 más `request_id` idempotente. Resultado por GET o por callback firmado. |
| A1-D5 | Alertas en la consola en tiempo real (WS) más Slack saliente, con deduplicación y ventana de silencio. |
| A1-D6 | Capa de adaptadores de canal. Web/iframe funcional. WhatsApp Cloud API y Messenger implementados y probados con transporte simulado; la activación real requiere credenciales de Meta. |
| A1-D7 | Snippet `embed.js` de una línea más editor visual con vista previa en vivo, dominios permitidos (`frame-ancestors`) y configuración versionada. |
| A1-D8 | `apps/agent-desk` evoluciona a la consola principal: navegación lateral, iconos `lucide-react`, estilo futurista oscuro, rutas diferidas y listas virtualizadas. |
| A1-D9 | Postgres OLTP transaccional más esquema estrella analítico alimentado por una tarea incremental. |
| A1-D10 | Local con SQLite y CI con Postgres. Todo se escribe con el ORM (sin SQL específico de motor). |
| A1-D11 | NFR de rendimiento y saturación de la sección 4 (sin prueba de carga automatizada). |
| A1-D12 | Compatibilidad P10: todo es aditivo; el widget, el protocolo WS, la API actual y los textos del bot siguen igual. |
| A1-D13 | Diagramas Mermaid en `bfi-docs/` más OpenAPI 3.1 (drf-spectacular) en `/api/docs/` y guía de integración. |
| A1-D14 | Entrega en cuatro unidades secuenciales, con su ciclo de pruebas y aprobación cada una: U1 → U2 → U3 → U4. |

**CONSEQ (A1-D10)**: no podrás comprobar en local bloqueos `select_for_update` reales, planes de consulta ni índices parciales de Postgres sin instalar Postgres o Docker. Eso lo cubre el job `test:postgres` de CI.
**CONSEQ (A1-D6)**: no podrás recibir ni enviar mensajes reales de WhatsApp o Facebook sin una app de Meta verificada, `META_APP_SECRET`, `WHATSAPP_TOKEN` o `PAGE_TOKEN`, y una URL pública HTTPS para el webhook.
**CONSEQ (A1-D11)**: sin prueba de carga, los números de rendimiento son metas de diseño. Se verifican por construcción (encolar sin I/O y medir tiempos en tests), no por medición bajo carga real.

## 2. Requisitos funcionales

### U1. Plataforma de integración

**FR-01 Tokens de integración**
- Modelo `Integration`: nombre, tipo (`slack`, `wuala`, `generic`), URL de callback opcional, exigencia de HMAC, activo y creador.
- Modelo `IntegrationToken`: prefijo visible, hash SHA-256 del secreto, scopes, `expires_at`, `revoked_at` y `last_used_at`.
- Formato del token: `wst_<prefijo8>_<secreto32>`, generado con `secrets`. El texto completo se devuelve una sola vez. La comparación es en tiempo constante.
- Scopes: `hooks:write`, `contracts:validate`, `contracts:execute`, `requests:read`.
- API (solo agentes de nivel administrador):
  - Gestión de integraciones: crear, listar y desactivar.
  - Gestión de tokens: emitir, revocar y rotar. La rotación crea uno nuevo y deja el anterior con 24 h de gracia.

**FR-02 Webhook de entrada** (`POST /api/v1/hooks/inbound/`)
- Autenticación: `Authorization: Bearer wst_…`. Respuestas:
  - 401 si el token no existe o está revocado o vencido.
  - 403 si falta el scope.
- Cabecera `Idempotency-Key` obligatoria. Repetir la misma clave devuelve el mismo `request_id`, con 200 en vez de 202.
- Si la integración exige HMAC, también son obligatorias:
  - `X-WS-Timestamp`: ventana de ±300 s.
  - `X-WS-Signature: sha256=<hex>`, calculada sobre `timestamp + "." + body`.
  - Un nonce guardado en caché, para impedir repeticiones.
- Sobre de entrada: `{ "type": ..., "data": {...}, "callback_url"?: ... }`.
- Tipos admitidos: `conversation.open`, `contract.validate`, `contract.execute`, `note.create` y `alert.raise`.
- Respuestas de error:
  - 413 si el cuerpo supera 64 KB.
  - 422 si el sobre es inválido, con validación tolerante a campos extra.
  - 429 si se supera el límite por token.
  - 503 con `Retry-After` cuando hay saturación (load shedding).
- El modelo `InboundRequest` registra integración, clave, tipo, payload, estado (`accepted`, `processing`, `done`, `failed`), resultado, intentos y tiempos.
- Consulta del resultado: `GET /api/v1/hooks/requests/{request_id}/` (scope `requests:read`, solo las peticiones de la propia integración).

**FR-03 Validación por contrato**
- Modelo `Contract`:
  - Identificación: `key` (p. ej. `order.cancel`), `version`, `title` y `enabled`.
  - `input_schema`: subconjunto de JSON Schema.
  - `lookups`: lista de `operationId` de lectura con el mapeo de sus parámetros.
  - `preconditions`: DSL de condiciones existente en `rules.py`, con mensaje por condición.
  - Acción: `action_operation` opcional y `requires_approval`.
- Modelo `ContractValidation`: contrato y versión, origen (conversación, inbound request o consola), entrada, hechos, resultado (`valid`, `invalid` o `error`), violaciones, duración y clave de idempotencia.
- Endpoints:
  - `GET /api/v1/contracts/`: catálogo.
  - `POST /api/v1/contracts/{key}/validate`: valida en línea con un presupuesto de 5 s. Si se excede, responde 202 y queda en asíncrono.
  - `POST /api/v1/contracts/{key}/execute`: valida y luego ejecuta con idempotencia. Si el contrato exige aprobación, crea una `Correction` propuesta y reusa el flujo existente.
- Los contratos son editables desde el admin y la consola. Su JSON se valida al guardar (`clean()`).
- Contratos precargados:
  - `order.cancel`: el pedido existe, su estado no es `delivered` ni `cancelled` y no tiene incidencia técnica.
  - `order.change_slot`: franja válida, distinta de la actual, y pedido en `in_progress`.
- Un contrato inválido nunca ejecuta la acción. Una ejecución en `running` jamás se reejecuta (regla existente).

**FR-04 Callbacks salientes**
- Al terminar, se hace `POST` a `callback_url` con el resultado, firmado con HMAC (`X-WS-Signature`).
- Reintentos con backoff exponencial y full jitter: hasta 5, con tope de 60 s.
- Protección SSRF:
  - HTTPS obligatorio en producción.
  - Se rechazan IP privadas, loopback y link-local tras resolver el DNS.
  - Sin seguir redirecciones.
- Si se agotan los intentos, se genera una alerta.

**FR-05 Backoff y aislamiento**
- `backoff_delay` unificado con full jitter (`random(0, min(cap, base·2^n))`) para lecturas, tareas y callbacks.
- Bulkhead por proveedor: semáforo de concurrencia en caché que limita las llamadas simultáneas a Wuala, Anthropic, Meta y los callbacks. Al alcanzar el límite responde `TransientError` (se reintenta, sin bloquear el worker).
- Se mantienen el circuit breaker y el rate limiter existentes.

**FR-06 Alertas**
- Modelo `Alert`: `fingerprint`, tipo, severidad (`info`, `warning` o `critical`), origen, mensaje, datos, `count`, `first_seen`, `last_seen`, estado (`open`, `acked` o `resolved`) y quién la atendió.
- `raise_alert(kind, severity, source, message, data)` deduplica por fingerprint: dentro de la ventana de silencio (5 min por defecto) solo incrementa `count`.
- Tras el commit, la alerta se difunde por WS al grupo de agentes (evento nuevo `alert`, aditivo) y, si es `warning` o superior, se envía a Slack (`SLACK_ALERT_WEBHOOK_URL`) por `safe_delay`.
- Disparadores:
  - Se abre un circuit breaker.
  - Cae el broker (`safe_delay`).
  - Hay casos atascados.
  - Falla la ejecución de un contrato.
  - Se agotan los reintentos de un callback.
  - Se activa el load shedding.
  - Llega una alerta externa (`alert.raise`).
- API para la consola: listar, reconocer y resolver.

### U2. Omnicanal e iframe

**FR-07 Adaptadores de canal**
- Protocolo `ChannelAdapter`:
  - `verify(request)`.
  - `parse(request) → list[InboundMessage]`: el mensaje normalizado es inmutable y usa `__slots__`.
  - `send(conversation, message)`.
- Registro de adaptadores por `kind`: `web`, `whatsapp`, `messenger`. Añadir uno nuevo no exige tocar el núcleo.
- Modelo `Channel`: tipo, nombre, configuración no secreta y referencias a secretos por variable de entorno.
- `Conversation` gana `channel` y `external_thread_id` (aditivo, nullable).
- Entrada Meta por `/api/v1/channels/{kind}/webhook/`:
  - `GET`: verificación con `hub.challenge`.
  - `POST`: firma `X-Hub-Signature-256`, idempotencia por id de mensaje y procesamiento asíncrono.
  - Todo mensaje entrante entra por `services.py`.
- Salida: los mensajes públicos del bot y del agente en conversaciones de canal externo se envían por el adaptador, encolados con `safe_delay`, y pasan por resilience y bulkhead.
- Las opciones del bot se convierten en botones o listas del canal, o en texto numerado si el canal no los admite.

**FR-08 Widget instalable y editable**
- Modelo `WidgetConfig`:
  - Identificación: `public_key`, nombre y canal.
  - Apariencia y textos: tema (colores, radio, fuente), saludo, título, avatar y posición.
  - Acceso: `allowed_origins`.
  - Versionado: `version`, `published_at` y borrador frente a publicado.
- `GET /api/v1/widget/{public_key}/config`: público, solo la versión publicada, con caché y `ETag`.
- Snippet: `<script src="https://…/embed.js" data-widget="KEY" async></script>`. Crea una burbuja flotante y un iframe aislado (`sandbox` con lo mínimo necesario) y se comunica con `postMessage` usando un origen validado.
- La página del iframe se sirve con `Content-Security-Policy: frame-ancestors <allowed_origins>` según la clave.
- La sesión del widget registra el origen y lo rechaza si no está permitido.
- Editor en la consola: formulario más vista previa en vivo (iframe actualizado por `postMessage` sin recargar), con acciones de publicar y de copiar el snippet.

### U3. Consola

**FR-09 Consola principal** (evoluciona `apps/agent-desk`)
- Shell con barra lateral de iconos, rutas diferidas (`React.lazy`), tema futurista (oscuro, acentos neón, superficies glass) y tokens CSS.
- Accesibilidad AA: contraste, foco visible y `prefers-reduced-motion`.
- Secciones:
  - **Inicio**: KPIs en vivo (abiertas, en cola, tiempo de espera, CSAT, validaciones, alertas) y series temporales.
  - **Conversaciones**: la vista actual de atención con lista virtualizada.
  - **Integraciones y tokens**.
  - **Contratos**: catálogo, editor y probador de validación.
  - **Canales**.
  - **Editor de widget**.
  - **Alertas**: en tiempo real, con reconocer y resolver.
  - **Base de conocimiento**: enlaces a la gestión existente.
- Actualizaciones en tiempo real por el WS de agente existente (eventos aditivos `alert` y `metrics`). Datos de servidor con caché por clave y revalidación.

### U4. Datos, caché y documentación

**FR-10 Esquema estrella**
- Dimensiones: `DimDate` (pre-generada), `DimChannel`, `DimAgent`, `DimTopic` e `DimIntegration`.
- Hechos:
  - `FactConversation`: una fila por conversación, con upsert. Incluye esperas, duración, CSAT, escalado y resultado.
  - `FactContractValidation`: una fila por validación.
  - `FactMessageDaily`: agregado diario por conversación y emisor, para no copiar cada mensaje.
- ETL incremental (Celery beat, cada 60 s):
  - Marca de agua por `updated_at` o `id`.
  - Lectura en lotes (`iterator(chunk_size)`) y escritura con `bulk_create(update_conflicts=True)`.
  - Idempotente y reanudable.
- La API analítica (`/api/v1/analytics/...`) lee solo del esquema estrella y se cachea.

**FR-11 Caché**
- Cache-aside con TTL y protección contra estampida (lock de recomputación más servir el valor anterior durante la recarga), en un único helper reutilizable.
- `ETag` y `Cache-Control` en la configuración del widget y en el catálogo de contratos.
- Invalidación por evento al guardar.
- Redis en producción; LocMem en local.

**FR-12 Documentación**
- OpenAPI 3.1 en `/api/schema/` y Swagger UI en `/api/docs/`. En producción solo para usuarios autenticados de nivel administrador.
- `bfi-docs/amendments/amendment-1/docs/`:
  - Guía de integración: tokens, firma, ejemplos en curl, JS y Python, y códigos de error.
  - Catálogo de contratos.
  - Diagramas Mermaid: acciones por caso de uso, ciclo del WebSocket en JS (estados, reconexión con backoff y jitter, cola de salida), agentes Python (bot, validador, ETL, callbacks y alertas), arquitectura y modelo estrella.

## 3. Requisitos de seguridad

- **SEC-A1-01**: tokens almacenados solo como hash. Nunca se registran en logs (se enmascaran a `wst_<prefijo>…`) y se comparan en tiempo constante.
- **SEC-A1-02**: el webhook aplica autenticación, scope, tamaño máximo, rate limit por token y anti-replay con HMAC. Un mismo `Idempotency-Key` nunca ejecuta dos veces.
- **SEC-A1-03**: los callbacks tienen protección SSRF (sección FR-04).
- **SEC-A1-04**: los webhooks de Meta verifican la firma con `META_APP_SECRET`. Los secretos solo se leen de variables de entorno.
- **SEC-A1-05**: el widget aplica `frame-ancestors` por clave, validación de `postMessage` por origen y saneo de la configuración. Los colores deben coincidir con `#hex`, y los textos se escapan y tienen longitud acotada.
- **SEC-A1-06**: la API de gestión (tokens, contratos, canales, widget y alertas) exige un agente autenticado. Las operaciones de gestión requieren nivel administrador.
- **SEC-A1-07**: se auditan la creación y revocación de tokens, la publicación del widget y la edición de contratos.

## 4. Requisitos no funcionales (A1-D11)

| Id | Requisito |
|---|---|
| NFR-A1-01 | Las lecturas cacheadas de la API responden con p95 < 200 ms. |
| NFR-A1-02 | La ingesta del webhook tarda < 50 ms: valida, persiste y encola, sin I/O externo en la petición. |
| NFR-A1-03 | 500 conexiones WS concurrentes por proceso ASGI. Los consumers no guardan estado por conexión más allá de lo mínimo. |
| NFR-A1-04 | Backoff exponencial con full jitter y tope en todos los reintentos. |
| NFR-A1-05 | Bulkhead por proveedor más el circuit breaker y el rate limiter existentes. |
| NFR-A1-06 | Load shedding: 503 con `Retry-After` cuando hay más de N `InboundRequest` pendientes (configurable). |
| NFR-A1-07 | Caché con TTL y protección contra estampida. |
| NFR-A1-08 | Memoria: ETL por lotes con `iterator()`, `only()`/`values()` en listados, paginación por cursor en las listas nuevas, estructuras acotadas y `__slots__` en mensajes normalizados. |
| NFR-A1-09 | Complejidad: deduplicación y anti-replay O(1) por clave de caché; ETL O(Δ) por lote; búsquedas por índice (sin N+1, con `select_related`/`prefetch_related`). |
| NFR-A1-10 | Frontend: rutas con code-splitting, listas virtualizadas en más de 100 elementos y presupuesto de bundle inicial de la consola ≤ 250 KB gzip. |
| NFR-A1-11 | Código: serializadores simples y explícitos, servicios con constructores claros (inyección de cliente, reloj y caché para tests) y sin estado global mutable. |

## 5. Extensiones para el amendment (propuesta)

| Extensión | Antes | Propuesta | Motivo |
|---|---|---|---|
| Security Baseline | todas | todas | sin cambio |
| Django REST | Sec, Async, Model | **+ Api (B)**, solo para `/api/v1/` nuevo | API pública nueva; la API existente queda exenta (P10) |
| Async Integration | C | **A, B, C, D** | ingesta encolada, workers que reusan servicios, reproceso y auditoría |
| Integrations | B | **A, B, C** | webhooks entrantes (Bearer, Meta), salida (callbacks, Meta, Slack), payloads y anticorrupción de canales |
| Frontend | C | **B + C** | estado de servidor con caché por clave en la consola |
| PBT | parcial (02, 03, 07, 08, 09) | igual | aplicado a firma/HMAC, backoff, deduplicación y DSL de contratos |

Aprobar este documento aprueba también esta configuración de extensiones. Para cambiarla, pide cambios.

## 6. Fuera de alcance

- Activación real en Meta: alta de la app, verificación del negocio y plantillas de WhatsApp.
- Prueba de carga automatizada.
- Instalar Postgres en local.
- Cambios en el lado de Wuala.
- Facturación de las integraciones.
- Otros canales (Telegram, Instagram, email). Quedan habilitados por la interfaz de adaptadores, pero no se implementan.

## 7. Criterios de aceptación globales

- pytest, Vitest, lint, typecheck y build en verde.
- AGATE en verde, con nuevos checks para el webhook (sin `.delay` y sin I/O síncrono) y los timeouts de los nuevos clientes.
- `smoke_e2e.py` ampliado con estos escenarios:
  - Token, webhook firmado y su resultado.
  - Contrato válido e inválido.
  - Replay rechazado.
  - Alerta por WS.
  - Webhook de WhatsApp simulado con su respuesta.
  - `embed.js`, más la configuración del widget con `ETag`.
- BT-SMOKE por HTTP de cada URL nueva: `/api/docs/`, `/embed.js`, la configuración del widget y las rutas de la consola.
