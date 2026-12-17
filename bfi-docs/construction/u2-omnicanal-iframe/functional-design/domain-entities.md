# Entidades de dominio: U2 Omnicanal e iframe instalable

**Decisiones**: FD-U2 Q1..Q15 = A ("todas las recomendadas").

Convenciones heredadas de U1:
- migraciones solo aditivas;
- sin `default=[]`/`{}` (se usan callables);
- ids públicos opacos;
- secretos nunca en claro.

## Channel (`omnichannel`, nuevo)
| Campo | Tipo | Reglas |
|---|---|---|
| kind | Char(12): `web` \| `whatsapp` \| `messenger` | extensible por registro de adaptadores (FR-07) |
| name | Char(80), único | visible en el panel («WhatsApp Ventas») |
| external_id | Char(64), en blanco | `phone_number_id` (WhatsApp) o `page_id` (Messenger). Vacío en `web`. Es **único por tipo cuando no está vacío** (UniqueConstraint condicional, Q9) |
| config | JSON | datos **no secretos**: número visible, versión de la Graph API y nombre por defecto del cliente |
| token_env / app_secret_env / verify_token_env | Char(64), en blanco | **nombres** de variables de entorno (`^[A-Z][A-Z0-9_]{2,63}$`), nunca el valor (Q8). Obligatorios en `whatsapp`/`messenger`; vacíos en `web` |
| is_active | Bool | un canal inactivo ignora la entrada y no envía |
| created_by / created_at / updated_at | | |

**Derivados**:
- `secret(name)`: lee `os.environ[self.<name>_env]`. Si la variable falta, el canal queda **mal configurado** (alerta `channel.misconfigured`).
- `supports_buttons`, `max_buttons`, `max_list` y `max_text`: los define el adaptador, no el modelo.

## ChannelInbound (`omnichannel`, nuevo): bandeja de entrada de Meta
| Campo | Tipo | Reglas |
|---|---|---|
| channel | FK Channel (PROTECT) | |
| external_id | Char(128) | id del mensaje (`wamid…`, `mid…`) o del acuse de estado. `UniqueConstraint(channel, external_id)` → efecto una sola vez |
| kind | Char(8): `message` \| `status` | |
| thread_id | Char(64) | teléfono (`wa_id`) o PSID |
| payload | JSON | el evento normalizado, acotado a 16 KB. Se vacía al purgar |
| status | Char(10): `accepted` \| `processing` \| `done` \| `failed` \| `ignored` | |
| error_code | Char(40) | |
| conversation | FK Conversation, null | |
| received_at / finished_at / purged_at | DateTime | índice `(status, received_at)` |

## OutboundDelivery (`omnichannel`, nuevo): una por mensaje saliente a canal externo
| Campo | Tipo | Reglas |
|---|---|---|
| message | OneToOne Message (CASCADE) | solo mensajes públicos del bot o del agente en conversaciones de canal externo |
| channel | FK Channel (PROTECT) | |
| status | Char(16): `pending` \| `sent` \| `delivered` \| `read` \| `failed` \| `blocked_window` | **monótono**: `pending < sent < delivered < read`. `failed` y `blocked_window` son terminales (Q5, Q7) |
| external_id | Char(128), en blanco | id que devuelve Meta. Índice único condicional (no vacío), para cruzarlo con los acuses |
| attempts | PositiveSmallInt | |
| error_code / error | Char(40) / Char(300) | sin datos sensibles |
| created_at / updated_at | | |

## WidgetConfig (`widgets`, nuevo)
| Campo | Tipo | Reglas |
|---|---|---|
| public_key | Char(20), único | `wk_` + 16 caracteres base32 en minúscula. **No es secreta**: va en el snippet |
| name | Char(80), único | |
| channel | FK Channel (`kind=web`, PROTECT) | se crea junto con el widget. Etiqueta sus conversaciones |
| draft | JSON | `{theme, texts, allowed_origins}`, validado por `schema.py` al guardar (Q10, Q11) |
| published | JSON | copia validada del borrador en el momento de publicar. Vacío = nunca publicado (no se puede instalar) |
| version | PositiveInt | aumenta en cada publicación (Q12) |
| published_at / published_by | | |
| is_active | Bool | inactivo = configuración 404 y frame 404 |
| created_by / created_at / updated_at | | |

## WidgetVersion (`widgets`, nuevo): historial inmutable
| Campo | Tipo | Reglas |
|---|---|---|
| widget | FK WidgetConfig (CASCADE) | `UniqueConstraint(widget, version)` |
| version | PositiveInt | |
| config | JSON | lo publicado en esa versión |
| published_by / published_at | | |

Volver a una versión anterior copia su `config` al borrador y publica, con lo que se crea una versión **nueva**. El historial nunca se reescribe.

## Conversation (existente, ampliación aditiva)
| Campo | Tipo | Reglas |
|---|---|---|
| channel | FK Channel, null (SET_NULL) | `null` = conversación del widget anterior, sin clave (P10, Q15) |
| external_thread_id | Char(64), en blanco | teléfono o PSID. Índice `(channel, external_thread_id, status)` para resolver el hilo en O(log n) |

`context` (que ya existe) guarda además:
- `origin`: la página que abrió el widget;
- `widget_key`;
- `identity_verified: false`, cuando la página pasó los datos del visitante (Q13).

## Customer (existente, sin campos nuevos)
- En canales externos, `external_id = "<kind>:<channel_id>:<thread_id>"` permite reutilizar el cliente por canal y número (Q1).
- `phone` toma el `wa_id` en WhatsApp.
- `name` toma el nombre de perfil de WhatsApp. En Messenger es «Cliente Messenger ····<4 últimos del PSID>»: en U2 no se consulta la Graph API de perfil.

## Message (existente, sin campos nuevos)
- `client_msg_id` de la entrada es `"<wa|fb>:" + sha256(external_id)[:40]` (≤ 64), así se deduplica también en la conversación.
- `payload` guarda:
  - en mensajes no textuales: `{"media": {"type", "id", "mime"}}` (Q4);
  - en respuestas interactivas: `{"value": …}`.

## Relaciones
```mermaid
erDiagram
    Channel ||--o{ ChannelInbound : recibe
    Channel ||--o{ OutboundDelivery : envía
    Channel ||--o{ Conversation : etiqueta
    Channel ||--|| WidgetConfig : "web (1 por widget)"
    WidgetConfig ||--o{ WidgetVersion : publica
    ChannelInbound }o--o| Conversation : "agrega a"
    Conversation ||--o{ Message : contiene
    Message ||--o| OutboundDelivery : "se entrega por"
```
