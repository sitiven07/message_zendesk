# Entidades de Dominio — wuala-support-hardening

Solo se documentan las entidades **que cambian** o las **nuevas** (el resto, ver `inception/reverse-engineering/api-documentation.md`).

## Correction (cambio aditivo)
| Campo | Tipo | Nuevo | Regla |
|---|---|---|---|
| `idempotency_key` | string(80), único, nulo | ✅ | `corr:{conversation_id}:{seq}:{rule_id}`. Nulo en los registros previos. Se envía como `Idempotency-Key` |
| `status` | enum | — | Se usa `running` también en las correcciones automáticas (antes solo en las aprobadas) |

Estados y transiciones:

```mermaid
stateDiagram-v2
  [*] --> proposed: regla con aprobación
  [*] --> running: regla automática (persistida antes de llamar)
  proposed --> approved: agente aprueba
  proposed --> rejected: agente rechaza
  approved --> running: execute_correction
  running --> executed: API 2xx
  running --> failed: API error, circuito abierto o huérfano
  executed --> [*]
  failed --> [*]
  rejected --> [*]
```

Alternativa en texto: `proposed → approved → running → executed|failed`; `proposed → rejected`; las automáticas empiezan en `running`. Un `running` encontrado en una reentrega se trata como **huérfano**: pasa a `failed` (motivo "estado incierto, revisar en Wuala") y el caso se escala. **Nunca** se vuelve a llamar a la API.

## Conversation (sin cambios de esquema)
- `bot_state` en `awaiting_ai`/`awaiting_operation` + `updated_at` sirven para detectar casos atascados (el índice `conv_activity_idx` cubre el estado; el volumen es bajo).
- `context.seq` sigue siendo la llave anti-obsoletos.

## Estado efímero (caché, sin BD)
| Clave | Contenido | TTL |
|---|---|---|
| `cb:{provider}` | `{state: closed/open/half_open, failures, opened_at}` | 10 min |
| `rl:{provider}:{ventana}` | contador de la ventana fija de 1 s | 2 s |
| `lock:assign`, `presence:agent:*` | (existentes) | — |

## Esquemas declarativos (validados, no persistidos aparte)
- **Condition**: `{fact: str (1..120, ruta a.b.c), op: enum[eq,ne,in,not_in,gt,gte,lt,lte,contains,exists,missing], value?: any}`. `value` es obligatorio salvo con `exists`/`missing`; `in`/`not_in` exigen una lista.
- **FactSpec**: `{name: identificador, operation: operationId existente en el spec, params?: dict}`.
- **Rule params/body**: dict JSON; los placeholders `{x.y}` deben tener sintaxis válida.
