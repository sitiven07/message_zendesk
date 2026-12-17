# Modelo de Lógica de Negocio — wuala-support-hardening

## 1. Operación con corrección automática idempotente (RF-03)

```mermaid
sequenceDiagram
  participant T as run_operation
  participant DB as BD
  participant W as API Wuala
  T->>DB: is_current(seq)? si no, stale
  T->>W: lecturas facts (reintentables)
  T->>T: evaluate reglas
  T->>DB: get_or_create Correction por idempotency_key
  alt ya existia en running, executed o failed
    T->>DB: no llamar; continuar segun estado
  else creada nueva en running
    T->>W: escritura con Idempotency-Key, sin reintento
    W-->>T: 2xx o error
    T->>DB: executed o failed
  end
  T->>DB: deliver_answer o escalate (con lock y seq)
```

Alternativa en texto: leer los facts (con reintento) → evaluar → **persistir la intención** (`running`, `get_or_create` por clave) → llamar a la escritura una sola vez → guardar el resultado → responder o escalar.

**Continuación desde el estado persistido** (reentrega):
- `executed` → `deliver_answer` con el mensaje guardado.
- `failed` → escalar (motivo guardado).
- `running` → huérfano → `failed` + escalar ("estado incierto").

## 2. Política de reintentos y escalamiento de tareas (RF-02)
| Error | Clasificación | Acción |
|---|---|---|
| `IntegrationError` transitorio en lecturas (timeout, 5xx, 429, red) | transitorio | reintentar la **lectura** dentro del cliente: máx. 2, backoff `0.5·2^n` s ± jitter, respeta `Retry-After` (tope 5 s) |
| `NotFound` | hecho válido | fact = None (igual que hoy) |
| `CircuitOpen` | no transitorio a corto plazo | escalar de inmediato |
| Error inesperado en la tarea (bug, BD) | desconocido | `self.retry` (máx. 2, backoff con jitter). Agotado → `escalate_stuck(conv, motivo)` |
| Fallo de la escritura | no reintentable | `failed` + escalar (prioridad 2) |

`escalate_stuck(conversation_id, seq, reason)`: con lock, **solo si** `is_current(seq)` → `bot_typing(False)` + `escalate(reason, priority=2)` + evento `flow.stuck_escalated` + `log.error` (alerta operativa, AIN-RES-03).

## 3. Barrido de casos atascados (RF-02.3)
Tarea beat cada 30 s: `Conversation(status=bot, bot_state∈{awaiting_ai, awaiting_operation}, updated_at < now − SUPPORT_STUCK_ESCALATE_SECONDS[60])`, máximo 200. Para cada caso, con lock: se vuelve a comprobar la condición → escalar con "El caso superó el tiempo de espera (Ns) en <estado>". Así se cubren el worker caído, la tarea perdida y el broker caído.

## 4. Publicación con broker caído (RF-01.3)
`transaction.on_commit(lambda: safe_delay(task, …, on_fail=escalate_stuck))`: si `.delay()` lanza un error del broker (`OperationalError`/`kombu` connection error), se registra el error y se escala el caso en una transacción nueva. El cliente **ya no ve "Error interno"**: el mensaje se guardó y el caso pasa a la cola humana.

## 5. Rate limiter y circuit breaker salientes (RF-06)
- **Rate limit** (ventana fija de 1 s en caché, por proveedor): si se supera `WUALA_API_RATE`, se espera hasta la siguiente ventana (tope 1 s); si sigue lleno → `IntegrationError("rate_limited")` (transitorio).
- **Circuit breaker** por proveedor: `closed` → tras **5** fallos consecutivos (red, timeout, 5xx) → `open` durante **30 s** → `half_open` deja pasar **1** llamada: si tiene éxito → `closed`; si falla → `open`. 4xx/404 no cuentan como fallo del proveedor.
- El cliente se usa como context manager (`with get_wuala_client() as c:`) y se cierra siempre.

## 6. Readiness (RF-08)
`GET /api/health/ready/` (AllowAny, sin datos sensibles): `db` (`connection.ensure_connection()`), `cache` (set/get de una clave efímera), `channels` (`group_send` a un grupo de sonda con timeout de 2 s). Todo OK → 200 `{"status":"ready"}`; si algo falla → 503 `{"status":"unavailable","checks":{"db":"ok","cache":"fail",…}}` (sin trazas).

## 7. Identificación de propiedades PBT (PBT-01)
| Componente | Propiedad | Categoría |
|---|---|---|
| `rules.render` | dado un string sin `{}`, `render(s) == s`; un placeholder único conserva el tipo del fact; las estructuras dict/list conservan su forma (mismas claves y longitud) | invariante |
| `rules.lookup` | `lookup(build_nested(path, v), path) == v` | ida y vuelta |
| `rules.condition_ok` | `eq(x,x)` es verdadero; `ne == not eq`; `in` coincide con `x in lista`; nunca lanza ante cualquier JSON | invariante / oráculo |
| `engine.normalize` | idempotente: `normalize(normalize(s)) == normalize(s)`; sin mayúsculas ni diacríticos | idempotencia |
| `engine._match_option` | si `value` pertenece a las opciones, devuelve `value`; el número `i` devuelve la opción `i` | oráculo |
| `mergeMessages` (TS) | resultado ordenado por id y sin ids duplicados; idempotente: `merge(merge(c,i),i) == merge(c,i)`; ningún optimista confirmado sobrevive | invariante / idempotencia |
| `lastMessageId` (TS) | igual a `max(id)` de los no pendientes (oráculo) | oráculo |
| Esquema de reglas | toda condición generada como válida pasa la validación; cada mutación inválida (op desconocido, sin `fact`) se rechaza | invariante |
