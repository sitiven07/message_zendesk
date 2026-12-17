# Modelo de lógica de negocio: U2 Omnicanal e iframe instalable

**Decisiones**: FD-U2 Q1..Q15 = A. Patrones heredados de U1:
- fachada `services`;
- bandeja transaccional con `claim(skip_locked)`;
- `dispatch.safe_delay` y `run_resilient`;
- resiliencia en el orden breaker → rate → bulkhead → HTTP;
- `cached()` anti-estampida.

## Módulos
| App | Módulo | Responsabilidad |
|---|---|---|
| `omnichannel` | `adapters/base.py` | `ChannelAdapter` (Protocol), con estos métodos: <ul><li>`parse(body) -> list[InboundEvent]`, función pura</li><li>`verify_signature(raw, header, secret)`</li><li>`render(message, options) -> list[OutboundPayload]`, función pura</li><li>`send(channel, payload) -> SendResult`</li><li>`classify_error(status, body) -> transient \| permanent \| recipient`</li></ul> |
| | `adapters/whatsapp.py`, `adapters/messenger.py` | Implementación por tipo (Graph API). El registro es `ADAPTERS = {"whatsapp": …, "messenger": …}` (FR-07: un canal nuevo = un adaptador más) |
| | `ingest.py` | Recepción HTTP sin I/O externo (AGATE-16): verificación, firma y creación de `ChannelInbound` |
| | `inbound.py` | Procesa un `ChannelInbound`: hilo, cliente y llamada a `conversations.services` |
| | `outbound.py` | Hook de salida, render, ventana de 24 h, envío resiliente y acuses |
| | `services.py` | Fachada: `register()`, `deliver()`, `apply_status()` y consultas para U3 |
| | `tasks.py` | `process_channel_inbound` (`ingest`), `deliver_message` (`callbacks`) y `purge_channel_data` (`default`). Todas con ruta en `CELERY_TASK_ROUTES` (AGATE-17) |
| | `api_v1.py` | Webhook de Meta, más `GET/POST /api/v1/channels/` para supervisores |
| `widgets` | `schema.py` | Validación de `theme`/`texts`/`avatar_url`/`allowed_origins`, contraste AA y comodines. Funciones puras: destino de PBT |
| | `services.py` | Fachada: `create`, `save_draft`, `publish`, `rollback`, `public_config` (con caché), `origin_allowed` y `frame_ancestors` |
| | `views.py` | `GET /api/v1/widget/{key}/config` y `GET /embed/frame/{key}/` (página del iframe) |
| | `static/widgets/embed.js` | Cargador para la página anfitriona (< 5 KB, sin dependencias) |

## Flujo 1: entrada de WhatsApp o Messenger
```mermaid
sequenceDiagram
    participant M as Meta
    participant V as api_v1 (webhook)
    participant I as ingest
    participant DB as Postgres
    participant Q as Celery ingest
    participant P as inbound.process
    participant C as conversations.services
    M->>V: POST cuerpo + X-Hub-Signature-256
    V->>I: check_capacity (pendientes > 1000 → 503)
    I->>I: read_body (≤ 256 KB) → ids de entrada → canal(es)
    I->>I: verify_signature(app_secret del canal)
    alt firma inválida
        V-->>M: 401 bad_signature (+ log security, alerta)
    end
    I->>DB: ChannelInbound por evento (ON CONFLICT ignora)
    V-->>M: 200 (sin I/O externo)
    I->>Q: on_commit → safe_delay(process_channel_inbound, id)
    Q->>P: claim(skip_locked) accepted→processing
    alt kind = status
        P->>DB: apply_status (monótono) → WS delivery.updated
    else kind = message
        P->>C: resolver hilo (BR-IN-07) / open_conversation(channel, thread)
        P->>C: post_customer_message(texto | descriptivo, value?, client_msg_id)
        C-->>P: bot responde (motor actual) → hook de salida
    end
    P->>DB: done | failed(error_code)
```
- Un error transitorio de la base de datos durante el procesamiento → `run_resilient` reintenta. El reintento es seguro porque `client_msg_id` es único por conversación.
- Si un evento queda en `processing` más de 5 minutos, `requeue_stale` lo reencola (patrón de U1).

## Flujo 2: salida a canal externo
```mermaid
sequenceDiagram
    participant C as conversations.services
    participant H as outbound.on_message (hook)
    participant DB as Postgres
    participant T as deliver_message (callbacks)
    participant A as Adapter
    participant G as Graph API
    C->>H: mensaje público (on_commit)
    H->>H: ¿conversación con canal externo activo? si no → nada
    H->>DB: OutboundDelivery(pending)
    H->>T: safe_delay(deliver_message, conversation_id)
    T->>T: candado por conversación (cache.add) – BR-OUT-03
    T->>DB: la pending más antigua
    alt último mensaje del cliente ≥ 24 h
        T->>DB: blocked_window + nota interna
    else
        T->>A: render(mensaje, opciones) – BR-OUT-04/05/06
        T->>A: send (breaker → rate → bulkhead → HTTP timeout)
        alt 2xx
            T->>DB: sent + external_id · resolve channel.misconfigured
        else transitorio
            T->>T: retry full jitter (≤ 5) · al agotar → failed + nota + alerta warning
        else permanente
            T->>DB: failed + alerta channel.misconfigured (critical)
        else destinatario inválido
            T->>DB: failed + nota (sin alerta)
        end
    end
    T->>T: suelta candado · si hay más pending → se reencola
```

## Flujo 3: widget instalable
```mermaid
sequenceDiagram
    participant P as Página del cliente
    participant E as embed.js
    participant F as iframe /embed/frame/KEY/
    participant B as Backend
    P->>E: <script src=".../embed.js" data-widget="wk_…" async>
    E->>B: GET /api/v1/widget/KEY/config (CORS por origen, ETag)
    B-->>E: {theme, texts, version} | 404
    E->>P: lanzador (color/ícono/posición/texto) – sin leer cookies de la página
    P->>E: clic en lanzador
    E->>F: crea iframe (sandbox, title, lazy) /embed/frame/KEY/
    B-->>F: HTML con CSP frame-ancestors = orígenes publicados
    F->>B: POST /api/widget/session/ {widget_key} + Origin
    B->>B: origin_allowed? no → 403 origin_not_allowed
    B-->>F: widget token + conversación (canal web, context.origin)
    F->>B: WebSocket (protocolo actual)
    F-->>E: postMessage ready / unread / close / resize
    P->>E: WualaSupport.identify({...}) → postMessage identify → F → PATCH de cliente
```

## Algoritmos clave
- **Coincidencia de origen**:
  - Normalización: minúsculas, sin `/` final, puerto por defecto omitido.
  - Coincidencia exacta, o comodín `https://*.d.tld` que acepta `https://x.d.tld` y `https://a.b.d.tld` (subdominios), pero **no** `https://d.tld` ni `https://xd.tld`.
  - Es una función pura, cubierta con PBT: un origen fuera de la lista nunca coincide.
- **Contraste**: luminancia relativa de WCAG 2.x, `(L1+0,05)/(L2+0,05)`. Función pura (PBT: simétrica y en el rango [1, 21]).
- **Selección de formato de opciones**: función pura `layout(kind, n) -> buttons | list | quick_replies | text` (PBT: devuelve siempre un formato válido para su `n`).
- **Partición de texto largo**: `split(text, max)`. Cada parte mide ≤ max, y al concatenarlas se recupera el texto salvo espacios en los cortes (PBT, ida y vuelta).
- **Monotonía de acuses**: `next_status(actual, nuevo)` nunca retrocede. Los estados terminales son absorbentes (PBT).

## Concurrencia y rendimiento
- Webhook: inserción masiva de eventos (`bulk_create(ignore_conflicts=True)`) y una sola transacción, sin I/O externo. Meta p95 < 50 ms.
- Configuración pública: `cached()` con TTL de 60 s, invalidada al publicar, con ETag sobre `version`. El `embed.js` estático lleva `Cache-Control: public, max-age=300`.
- Salida: el candado por conversación serializa el envío. Los envíos de distintas conversaciones van en paralelo, acotados por el bulkhead `meta` (10).
- Consultas O(log n) por índice: hilo `(channel, external_thread_id, status)`, entrega por `external_id` y bandeja `(status, received_at)`.

## Trazabilidad
| Requisito | Dónde |
|---|---|
| FR-07 omnicanal | `Channel`, adaptadores, Flujos 1 y 2, BR-IN y BR-OUT |
| FR-08 iframe instalable | `WidgetConfig`, `embed.js`, Flujo 3, BR-WG y BR-EM |
| SEC-A1-04 orígenes y clickjacking | BR-WG-02/05/06, BR-EM-02/03 |
| SEC-A1-05 firma de Meta y secretos | BR-IN-02, BR-CH-02, Q8 |
| NFR-R1/R2 latencia y saturación | BR-IN-03/04, sección de concurrencia |
| P10 compatibilidad | BR-WG-09, campos aditivos |
