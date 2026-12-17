# Documentación de API — wuala-support

## APIs REST
| Método | Ruta | Auth | Propósito |
|---|---|---|---|
| GET | `/health/` | pública | Liveness (`{"status":"ok"}`) |
| POST | `/api/auth/token/` | pública | Login JWT (`username`, `password`) → `access`, `refresh` |
| POST | `/api/auth/refresh/` | pública | Renovar access |
| GET | `/api/auth/me/` | JWT | Usuario y perfil de agente |
| POST | `/api/widget/session/` | pública, throttle `20/min`/IP | Abre (o reanuda con `resume_token`) un caso → `token`, `conversation_id`, `resumed` |
| GET | `/api/conversations/?status=&mine=1&q=&limit=` | Agente | Lista de casos (máx 200) |
| GET | `/api/conversations/{id}/messages/?before=&limit=` | Agente | Historial paginado hacia atrás |
| GET | `/api/conversations/{id}/events/` | Agente | Línea de tiempo |
| GET | `/api/canned-responses/` | Agente | Macros |
| GET | `/api/agents/` | Agente | Agentes y estados |
| GET | `/api/stats/` | Agente | Métricas del día |
| CRUD | `/api/knowledge/categories/`, `articles/`, `rules/` | JWT (lectura) / supervisor o staff (escritura) | Base de conocimiento |
| — | `/admin/` | sesión Django | Admin |

## Protocolo WebSocket
**Cliente** `ws/chat/?token=<widget_token>&after=<id>`: comandos `message.send {body, value?, client_msg_id}`, `typing`, `sync {after}`, `ping`. Eventos que recibe: `hello`, `sync`, `message.new`, `conversation.updated`, `typing`, `ack`, `error`, `pong`.

**Agente** `ws/agent/?token=<jwt>`: comandos `conversation.subscribe|unsubscribe|accept|resolve|transfer`, `message.send {conversation_id, body, internal?}`, `typing`, `correction.approve|reject`, `agent.status`, `ping`. Eventos que recibe: `hello`, `queue.changed`, `conversation.updated|assigned|unassigned|event`, `message.new`, `correction.updated`, `agent.status`, `typing`.

Cierres: 4401 (token inválido) y 4404 (caso no existe). Rate limit: 20 comandos cada 10 s (cliente) y 40 cada 10 s (agente).

## APIs Internas
### `conversations.services`
- `open_conversation(name, email, phone, external_id) -> Conversation`
- `post_customer_message(conversation_id, body, value, client_msg_id) -> Message`
- `post_agent_message(conversation_id, agent, body, internal, client_msg_id) -> Message`
- `escalate(conv, reason, level, priority)`, `assign(conv, agent, by, auto)`, `accept`, `resolve`, `transfer(…, to_agent_id | to_level, note)`, `set_agent_status`
- Errores: `ServiceError(code, message)` con códigos `not_found`, `forbidden`, `invalid_state`, `empty`, `too_long`, `invalid_status`.
### `integrations.openapi.OpenAPIClient`
- `call(operation_id, params, body) -> dict`; lanza `NotFound` (404) o `IntegrationError`.
### `integrations.rules`
- `gather_facts(topic, base, client, on_step)`, `evaluate(topic, facts) -> CorrectionRule | None`, `render(value, facts)`, `condition_ok(cond, facts)`.

## API Wuala consumida (spec incluido)
`getOrder`, `getGrillaManagement`, `cancelOrder`, `changeOrderSlot`, `updateOrderDates`, `updateOrderStatus`.

## Modelos de Datos
### Conversation
- **Campos**: customer (FK), status, bot_state, category, topic, attempts, context (JSON: `seq`, `order_id`, `slot`), required_level, priority, assigned_agent, escalation_reason, csat y timestamps.
- **Índices**: cola (`status, priority, queued_at`), agente y actividad.
### Message
- **Campos**: conversation, sender_type, agent, body, payload (JSON con `options`/`value`/`source`), visibility (public/internal), client_msg_id.
- **Validación**: único `(conversation, client_msg_id)` cuando no es nulo; body ≤ 4000 en el servicio.
### ConversationEvent
- `kind` y `data` JSON (auditoría y línea de tiempo).
### Agent
- user (1:1), level 1-3, status, max_concurrent, categories (M2M), is_supervisor.
### Category / Topic / Article / CorrectionRule
- Topic: `handler` (`kb`, `op_cancel`, `op_change_slot`, `op_finish`), `facts` JSON.
- CorrectionRule: `priority`, `conditions` JSON, `action`, `operation_id`, `params`, `body`, `redirect_category`, `requires_approval`, `customer_message`. **Sin validación de esquema del JSON** (hallazgo).
### Correction
- Estados: proposed → approved → running → executed/failed, o rejected; guarda los facts, la respuesta, el error y quién decidió.
