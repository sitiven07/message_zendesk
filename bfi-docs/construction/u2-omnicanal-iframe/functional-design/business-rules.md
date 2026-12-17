# Reglas de negocio: U2 Omnicanal e iframe instalable

**Decisiones**: FD-U2 Q1..Q15 = A ("todas las recomendadas").

## Entrada desde Meta (BR-IN)
- **BR-IN-01 Verificación** (`GET /api/v1/channels/{kind}/webhook/`):
  - Responde 200 con `hub.challenge` en texto plano si `hub.mode = subscribe` y `hub.verify_token` coincide (comparación en tiempo constante) con el de **algún** canal activo de ese tipo.
  - Si no, responde 403.
  - Un `kind` sin adaptador o `web` → 404 `unsupported_channel`.
- **BR-IN-02 Firma** (`POST`): `X-Hub-Signature-256: sha256=<hex>` = HMAC-SHA256 del cuerpo crudo con el app secret.
  - Del cuerpo solo se extraen los ids de entrada (`phone_number_id` / `page_id`), para elegir el canal y su secreto. **Nada se procesa antes de verificar la firma.**
  - Firma ausente o inválida → 401 `bad_signature`, evento en el logger `security` y alerta `channel.signature_invalid` (warning, deduplicada).
- **BR-IN-03 Tamaño y saturación**: cuerpo > 256 KB → 413. Más de 1000 `ChannelInbound` pendientes → 503 con `Retry-After: 30`, y Meta reintenta (misma histéresis y alerta `ingest.shedding` que U1, con source `channels`).
- **BR-IN-04 Respuesta rápida**: tras verificar, se crea una `ChannelInbound` por cada mensaje o acuse del lote y se responde **200 sin I/O externo**. El procesamiento va a la cola `ingest`. Meta exige 200 rápido; la meta es p95 < 50 ms (NFR-R1).
- **BR-IN-05 Ids desconocidos**: un `phone_number_id` / `page_id` sin canal, un canal inactivo o un tipo de evento no soportado (reacciones, ediciones) → se ignora con 200 (`ignored`) y se registra en el log. Así Meta no reintenta en bucle.
- **BR-IN-06 Idempotencia**: `UniqueConstraint(channel, external_id)`. Un reenvío de Meta no crea nada nuevo, y el procesamiento toma el registro con `skip_locked` y es de efecto único (como BR-PR-01).
- **BR-IN-07 Hilo** (Q1). Para `(channel, thread_id)` se busca la última conversación:
  - abierta (`bot`, `queued` o `assigned`) → el mensaje va ahí;
  - `resolved` con `bot_state = csat` → va ahí (el bot lo toma como calificación);
  - en otro caso → conversación nueva con `channel`, `external_thread_id` y el bot (Q2), reutilizando el `Customer` del canal y número.
- **BR-IN-08 Texto e interactivos**:
  - El texto pasa por `services.post_customer_message`, truncado a 4000 caracteres con «…».
  - La respuesta a un botón o a una lista (WhatsApp) o una respuesta rápida (Messenger) se pasa como `value` = el valor de la opción, igual que en el widget.
- **BR-IN-09 Mensajes no textuales** (Q4):
  - Se guarda un mensaje con texto descriptivo («📷 Imagen recibida», «🎤 Audio recibido», «📍 Ubicación recibida», «📄 Documento recibido», «💬 Sticker recibido») y `payload.media` con el tipo y el id.
  - Con el bot, el bot responde «Por ahora solo puedo leer texto 🙏» y repite las opciones del estado actual.
  - Con un agente, es un mensaje más.
  - No se descarga ningún archivo.

## Salida a canales externos (BR-OUT)
- **BR-OUT-01 Qué se envía**:
  - Se envían los mensajes **públicos** del bot y del agente en conversaciones cuyo `channel` es `whatsapp` o `messenger`.
  - No se envían las notas internas, los mensajes de sistema internos ni los eventos.
  - Las conversaciones `web` (o sin canal) siguen por WebSocket, sin cambios.
- **BR-OUT-02 Hook**: `conversations.services` invoca los hooks de salida registrados **tras el commit** de cada mensaje público. `omnichannel` crea la `OutboundDelivery(pending)` y encola `deliver_message` en la cola `callbacks`. El núcleo no conoce los canales.
- **BR-OUT-03 Orden**: los mensajes de una misma conversación se entregan **en orden**. La tarea entrega siempre la entrega `pending` más antigua de la conversación, con un candado por conversación (`cache.add`, TTL 30 s). Si el candado está tomado, reintenta en 1 s.
- **BR-OUT-04 Opciones del bot** (Q3):

  | Canal | Opciones | Formato |
  |---|---|---|
  | WhatsApp | 1 a 3 | botones de respuesta |
  | WhatsApp | 4 a 10 | lista |
  | WhatsApp | más de 10 | texto numerado |
  | Messenger | 1 a 13 | respuestas rápidas |
  | Messenger | más de 13 | texto numerado |

  - Las etiquetas se recortan al límite del canal: 20 caracteres en los botones de WhatsApp, 24 en las filas de lista y 20 en las respuestas rápidas.
  - El texto numerado repite el número que el bot ya entiende.
- **BR-OUT-05 Autor**: un mensaje del agente se envía con prefijo de autor: `*Ana*: …` en WhatsApp (negrita) y `Ana: …` en Messenger. El bot no lleva prefijo.
- **BR-OUT-06 Largo**: un texto que supera el máximo del canal (4096 en WhatsApp, 2000 en Messenger) se parte por párrafos o palabras en varios envíos consecutivos, del mismo `OutboundDelivery`.
- **BR-OUT-07 Ventana de 24 h** (Q5): si pasaron 24 h o más desde el último mensaje del **cliente** en la conversación:
  - el mensaje no se envía;
  - la entrega pasa a `blocked_window`;
  - se agrega la nota interna «Ventana de 24 h cerrada: el cliente debe escribir primero».

  Se aplica a WhatsApp y Messenger (misma política de Meta). Sin plantillas en U2.
- **BR-OUT-08 Fallos** (Q6):
  - **Transitorios** (5xx, 429, red, breaker abierto, bulkhead lleno): full jitter, 5 reintentos, base 2 s, tope 60 s. Al agotarse, la entrega queda `failed`, se agrega la nota interna «No se pudo entregar este mensaje por <canal>» y se dispara la alerta `channel.delivery_failed` (warning, source `channel:<id>`).
  - **Permanentes** (401/403, token inválido, variable de entorno faltante, 400 de parámetro): `failed` sin reintento, más la alerta `channel.misconfigured` (critical). Esta alerta se auto-resuelve con el siguiente envío exitoso del canal.
  - Un **destinatario inválido** (p. ej. número que no tiene WhatsApp) da `failed` con nota, sin alerta de canal.
- **BR-OUT-09 Acuses** (Q7): un acuse de Meta (`sent`, `delivered`, `read`, `failed`) actualiza la `OutboundDelivery` por `external_id`, **solo hacia adelante** (nunca de `read` a `delivered`). Un `failed` de Meta después de `sent` → `failed` con nota. Cada cambio se publica por WS (`delivery.updated`) a los agentes suscritos al caso.
- **BR-OUT-10 Protección**: cada canal externo usa el rate limiter y el circuit breaker del proveedor `meta` (20/s), y el bulkhead `meta` (10). Los envíos llevan `timeout=` explícito (INT-OUT-01/02/03).

## Canales (BR-CH)
- **BR-CH-01**: solo los supervisores crean y editan canales (U3 añade la pantalla; en U2 se hace por API y admin).
- **BR-CH-02**: los campos `*_env` guardan **nombres** de variables, nunca valores (Q8). La API muestra si cada variable está presente (`token_env_present: true/false`), nunca su contenido.
- **BR-CH-03**: varios canales del mismo tipo están permitidos y se distinguen por `external_id` (Q9).

## Widget (BR-WG)
- **BR-WG-01 Personalización cerrada** (Q10). El `schema.py` valida:
  - `theme`:
    - `primary`, `background` y `text` en `#RRGGBB`;
    - contraste **texto/fondo ≥ 4,5:1** (WCAG AA). El color del texto de los botones sobre `primary` se elige solo (blanco o casi negro, el de mayor contraste) y debe alcanzar 4,5:1; si no, error;
    - `radius` entre 0 y 24;
    - `font` en `system` \| `sans` \| `serif` \| `rounded` (pilas de fuentes del sistema, sin CDN externos);
    - `position` en `bottom-right` \| `bottom-left`;
    - `launcher_icon` en `chat` \| `help` \| `headset` \| `sparkles`.
  - `texts`:
    - `title` (≤ 40);
    - `greeting` (≤ 160);
    - `launcher_label` (≤ 24);
    - texto plano: se rechaza `<`, `>` y caracteres de control.
  - `avatar_url`: `https` (en local también `http`), ≤ 300, sin credenciales.
  - Claves desconocidas → error. No hay CSS ni HTML libre.
- **BR-WG-02 Orígenes permitidos** (Q11):
  - Cada origen es `scheme://host[:puerto]`, sin ruta, en minúsculas. Se admite el comodín de subdominio `https://*.dominio.tld`, solo en la etiqueta izquierda; nunca `*` solo.
  - Máximo 20.
  - `https` obligatorio fuera de local.
- **BR-WG-03 Publicación** (Q12):
  - Publicar exige un borrador válido y **al menos un origen** (si no, 422 `origins_required`).
  - Copia el borrador a `published`, aumenta `version`, crea el `WidgetVersion` e invalida la caché de la configuración.
  - Volver a una versión anterior la publica como versión nueva.
- **BR-WG-04 Configuración pública** (`GET /api/v1/widget/{key}/config`):
  - Devuelve solo lo publicado (`theme`, `texts` y `version`). **Nunca** devuelve `allowed_origins` ni el borrador.
  - Cacheada (anti-estampida de U1) con `ETag`/304 y `Cache-Control: public, max-age=60`.
  - CORS: refleja el `Origin` solo si está permitido.
  - Clave inexistente, sin publicar o inactiva → 404 `widget_not_found`.
- **BR-WG-05 Página del iframe** (`/embed/frame/{key}/`):
  - Se sirve con `Content-Security-Policy: frame-ancestors <orígenes publicados>`. Así el navegador bloquea la carga desde cualquier otro sitio.
  - Clave inválida → 404, con `frame-ancestors 'none'`.
  - La vista previa de la consola (`?preview=1`) agrega además el origen de la consola (`CONSOLE_ORIGIN`).
- **BR-WG-06 Sesión con origen**: `POST /api/widget/session/` acepta `widget_key` (aditivo).
  - Con clave: el `Origin` de la petición debe ser uno de los orígenes publicados, o la conversación se rechaza con 403 `origin_not_allowed`. La conversación queda con `channel` = el canal del widget, `context.origin` y `context.widget_key`.
  - Sin clave: comportamiento actual (Q15, P10).
- **BR-WG-07 Identificación** (Q13): `WualaSupport.identify({name, email, external_id})` rellena los datos del cliente.
  - Validados: nombre ≤ 120, email válido, `external_id` ≤ 120.
  - Quedan marcados con `context.identity_verified = false`, y el panel los muestra como **no verificados**.
  - Nunca otorgan permisos ni acceso a otras conversaciones.
- **BR-WG-08 Arranque** (Q14): la conversación de un widget arranca con el bot, igual que hoy. El widget solo cambia la apariencia y los textos (el `greeting` se muestra como encabezado, no como mensaje del bot).
- **BR-WG-09 Compatibilidad** (Q15):
  - El widget sin clave, `?mode=full` y los iframes actuales siguen funcionando.
  - `CORS_ALLOWED_ORIGINS` sigue aplicando a la API.
  - La API de configuración pública y la sesión con clave tienen su propio CORS por widget.

## Protocolo embed (BR-EM)
- **BR-EM-01**: mensajes `{source: "wuala-support", v: 1, type, data}`. Todo mensaje sin `source`/`v` correctos se ignora.
- **BR-EM-02** iframe → página:
  - `ready` (con la `version` de la configuración);
  - `unread` (`{count}`, solo mientras el chat está cerrado);
  - `close`;
  - `resize` (`{mode: "compact" | "full"}`).

  `embed.js` los acepta **solo** si `event.origin` es el origen del backend y `event.source` es su propio iframe.
- **BR-EM-03** página → iframe:
  - `open`;
  - `identify` (BR-WG-07);
  - `preview:config` (`{theme, texts}`), solo con `?preview=1` y solo si `event.origin` es `CONSOLE_ORIGIN`. Nunca se persiste.

  El iframe acepta `open`/`identify` solo de un origen publicado del widget.
- **BR-EM-04**: el iframe usa `sandbox="allow-scripts allow-same-origin allow-forms allow-popups"`. `allow-same-origin` hace falta para el almacenamiento y es seguro porque el iframe es de **otro** origen que la página.
- **BR-EM-05 Estado**:
  - `embed.js` recuerda abierto/cerrado en `localStorage` de la página (`ws:<key>:open`).
  - El iframe recuerda su `resume_token` (reanudación de la conversación, que ya existe) en su propio almacenamiento, particionado por sitio.
  - En pantallas < 640 px el chat abierto ocupa toda la pantalla.

## Retención (BR-RT, ampliación)
- **BR-RT-03**: `ChannelInbound` sigue la misma retención que `InboundRequest` (se vacía `payload` a los 30 días, en lotes). `OutboundDelivery` conserva sus metadatos (no tiene contenido propio: el texto está en `Message`).

## Alertas nuevas (BR-AL-01, ampliación)
| kind | Severidad | Auto-resolvable | Se resuelve cuando |
|---|---|---|---|
| `channel.delivery_failed` | warning | no | manual |
| `channel.misconfigured` | critical | sí | el siguiente envío exitoso del canal |
| `channel.signature_invalid` | warning | no | manual |

## Errores (catálogo v1, ampliación)
| HTTP | code |
|---|---|
| 401 | `bad_signature` (Meta) |
| 403 | `origin_not_allowed` |
| 404 | `widget_not_found`, `channel_not_found`, `unsupported_channel` |
| 413 | `payload_too_large` |
| 422 | `invalid_config` (con detalle por campo), `origins_required` |
| 503 | `overloaded` |
