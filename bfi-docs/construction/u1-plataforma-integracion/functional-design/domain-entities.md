# Entidades de dominio: U1 Plataforma de integración

Todos los modelos son nuevos, salvo que se diga lo contrario. Los JSONField usan default callable (`dict` o `list`), nunca literal. Las migraciones son aditivas.

## Integration (`integrations`)
| Campo | Tipo | Reglas |
|---|---|---|
| name | Char(80), único | obligatorio |
| kind | Char(16): `slack` \| `wuala` \| `generic` | informativo; no cambia la lógica |
| callback_url | URL(500), en blanco | validada por SSRF al guardar y al usar (BR-CB-01) |
| require_signature | Bool (default False) | si es True, el webhook exige HMAC (BR-WH-04) |
| signing_secret | Char(64) | generado con `secrets.token_hex(32)`. Se muestra una vez al crear o rotar. En reposo va cifrado con Fernet (`FIELD_ENCRYPTION_KEY`, derivada de `SECRET_KEY` si falta) |
| is_active | Bool (default True) | inactiva → 401 en todos sus tokens |
| created_by | FK Agent, null | auditoría |
| created_at / updated_at | DateTime | |

## IntegrationToken (`integrations`)
| Campo | Tipo | Reglas |
|---|---|---|
| integration | FK Integration (CASCADE) | |
| prefix | Char(8), único, indexado | 8 caracteres base32 en minúscula; se muestra como `wst_<prefix>…` |
| secret_hash | Char(64) | SHA-256 hex del secreto (el secreto tiene 32 bytes de entropía; no necesita KDF lento) |
| scopes | JSON list | subconjunto de `hooks:write`, `contracts:validate`, `contracts:execute`, `requests:read`; al menos uno |
| expires_at | DateTime | obligatorio, ≤ creación + 365 días; por defecto + 90 días (BR-TK-03) |
| revoked_at | DateTime, null | |
| grace_until | DateTime, null | lo fija la rotación: el token anterior vale hasta esta fecha |
| last_used_at | DateTime, null | se actualiza como máximo una vez por minuto (evita escribir en cada pedido) |
| created_by / created_at | | |

**Estado derivado** (no se guarda): `active` si no está revocado y `now < expires_at` y (`grace_until` es nulo o `now < grace_until`); en cualquier otro caso `inactive`.

## InboundRequest (`integrations`)
| Campo | Tipo | Reglas |
|---|---|---|
| public_id | UUID (default uuid4), único | es el `request_id` expuesto; nunca se expone el id numérico |
| integration | FK Integration (PROTECT) | |
| idempotency_key | Char(120) | `UniqueConstraint(integration, idempotency_key)` |
| type | Char(40), indexado | `conversation.open`, `contract.validate`, `contract.execute`, `note.create` y `alert.raise`; U2 añade `channel.message` |
| payload | JSON | se vacía al purgar (BR-RT-01) |
| callback_url | URL, en blanco | la del sobre o la de la integración |
| status | Char(12), indexado | `accepted` → `processing` → `done` \| `failed` |
| result | JSON | se vacía al purgar |
| error_code / error | Char(40) / Text | |
| attempts | SmallInt | intentos de proceso |
| callback_status | Char(12) | `none` \| `pending` \| `delivered` \| `exhausted` |
| callback_attempts | SmallInt | |
| conversation | FK Conversation, null | si el handler abrió o usó un caso |
| received_at / started_at / finished_at | DateTime | métricas de latencia (U4) |
| purged_at | DateTime, null | |

Índices: `(status, received_at)` para el conteo de saturación y la purga; `(integration, received_at)`.

## Contract (`contracts`)
| Campo | Tipo | Reglas |
|---|---|---|
| key | Slug con punto (`^[a-z][a-z0-9_]*(\.[a-z0-9_]+)+$`), 60 | junto con la versión, `UniqueConstraint(key, version)` |
| version | PositiveSmallInt | editar un contrato publicado crea una versión nueva; las validaciones guardan la suya |
| title / description | Char / Text | |
| enabled | Bool | solo una versión `enabled` por clave (UniqueConstraint condicional) |
| input_schema | JSON | JSON Schema (Draft 2020-12), validado como esquema al guardar |
| lookups | JSON list | `[{name, operation, params}]`, mismo formato que `Topic.facts`; solo operaciones GET del spec |
| preconditions | JSON list | `[{fact, op, value?, code, message}]`, la DSL de `rules.py` más `code` y `message` |
| action_operation | Char(80), en blanco | operationId no-GET del spec; vacío = contrato solo de validación |
| action_params / action_body | JSON | plantillas `{placeholder}` (`render`) |
| requires_approval | Bool | |
| customer_message | Text | mensaje que recibe el cliente o el caso al ejecutar |
| created_by / created_at | | |

## ContractValidation (`contracts`)
| Campo | Tipo | Reglas |
|---|---|---|
| public_id | UUID, único | expuesto |
| contract | FK Contract (PROTECT) | conserva la versión exacta |
| origin | Char(12): `webhook` \| `console` \| `conversation` | |
| inbound_request | FK InboundRequest, null | |
| conversation | FK Conversation, null | |
| input | JSON | se vacía al purgar |
| facts | JSON | se vacía al purgar |
| status | Char(8), indexado | `valid` \| `invalid` \| `error` |
| violations | JSON list | `[{code, message, path}]` |
| error_code | Char(40) | p. ej. `wuala_unavailable`, `budget_exceeded` |
| duration_ms | PositiveInt | |
| execution | Char(12) | `none` \| `pending_approval` \| `executed` \| `failed` |
| correction | FK Correction, null | cuando hay aprobación o ejecución |
| idempotency_key | Char(120), único, null | `execute` únicamente |
| created_at | DateTime, indexado | |

## Alert (`alerts`)
| Campo | Tipo | Reglas |
|---|---|---|
| fingerprint | Char(64), indexado | por defecto `sha256(kind + source)`; agrupa las repeticiones |
| kind | Char(40) | catálogo en BR-AL-01 |
| severity | Char(8): `info` \| `warning` \| `critical` | |
| source | Char(80) | p. ej. `wuala`, `integration:12`, `ingest` |
| message | Char(300) | sin secretos (BR-AL-06) |
| data | JSON | acotado a 4 KB |
| auto_resolvable | Bool | alertas de condición (BR-AL-04) |
| status | Char(8): `open` \| `acked` \| `resolved` | `UniqueConstraint(fingerprint)` condicional a `status != resolved`: una sola abierta por huella |
| count | PositiveInt | |
| first_seen / last_seen / notified_at | DateTime | `notified_at` controla la ventana de silencio de Slack |
| acked_by / acked_at / resolved_by / resolved_at | | |

## Correction (existente, ampliación aditiva)
- Sin campos nuevos. La `ContractValidation` apunta a la `Correction`.
- `rule` queda nulo y `rule_name` = `contract:<key>@v<version>`. El flujo de aprobación, la ejecución idempotente y el estado `running` no cambian.

## Conversation y Customer (existentes)
- No hay campos nuevos en U1.
- Para un caso de origen "integración", `Customer.external_id` lleva el dato enviado (o `int:<integration>:<order_id>`), `escalation_reason` lleva el motivo y `context["integration"]` el id. `context` ya existe.

## Relaciones

```mermaid
erDiagram
    Integration ||--o{ IntegrationToken : emite
    Integration ||--o{ InboundRequest : recibe
    InboundRequest |o--o| Conversation : "abre/usa"
    InboundRequest ||--o{ ContractValidation : origina
    Contract ||--o{ ContractValidation : versiona
    ContractValidation |o--o| Correction : "aprueba/ejecuta"
    Correction }o--|| Conversation : pertenece
    Alert }o..o{ InboundRequest : "fuente (por source)"
```
