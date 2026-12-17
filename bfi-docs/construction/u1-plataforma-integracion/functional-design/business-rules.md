# Reglas de negocio: U1 Plataforma de integración

**Decisiones**: FD-U1 Q1..Q9 = A (Q7 respondida "aa" e interpretada como A; queda registrado en la auditoría).

## Tokens (BR-TK)
- **BR-TK-01**: formato `wst_<prefix8>_<secret43>`.
  - El secreto es `secrets.token_urlsafe(32)`. Solo se guarda `sha256(secret)`.
  - La verificación busca por `prefix` (índice, O(1)) y compara con `hmac.compare_digest`.
- **BR-TK-02**: el token completo se devuelve una sola vez, en la respuesta de emisión o rotación. Ninguna API, log ni admin lo vuelve a mostrar; los logs usan `mask()` → `wst_<prefix>…`.
- **BR-TK-03**: vencimiento por defecto de 90 días y máximo de 365. No existe "sin vencimiento". Un `expires_at` fuera de rango → 400 `invalid_expiry`.
- **BR-TK-04**: los scopes se eligen de un catálogo cerrado, con al menos uno. Si falta el scope que pide la vista → 403 `insufficient_scope`.
- **BR-TK-05**: la rotación crea un token nuevo con los mismos scopes y vencimiento, y fija `grace_until = now + 24 h` en el anterior. Revocar es inmediato (`revoked_at = now`) y tiene efecto en el siguiente pedido.
- **BR-TK-06**: token inexistente, malformado, revocado, vencido, fuera de gracia o de una integración inactiva → 401 `invalid_token` con `WWW-Authenticate: Bearer error="invalid_token"`. Nunca se distingue el motivo (no da pistas a un atacante); el motivo exacto va al log con el token enmascarado.
- **BR-TK-07**: límite de 120 pedidos por minuto por token (`INGEST_RATE`, configurable). Exceso → 429 `rate_limited` con `Retry-After`.
- **BR-TK-08**: solo supervisores (`is_staff` o `is_supervisor`) emiten, revocan o rotan tokens y crean o editan integraciones. Cada acción queda en el log de auditoría (`audit` logger: actor, acción, integración y prefijo).

## Webhook de entrada (BR-WH)
Orden de evaluación fijo, del más barato al más caro:
1. **BR-WH-01** Autenticación (BR-TK-06) → 401.
2. **BR-WH-02** Scope: `hooks:write` para el sobre en general. Además, por tipo: `contract.validate` exige `contracts:validate` y `contract.execute` exige `contracts:execute` → 403.
3. **BR-WH-03** Rate por token (BR-TK-07) → 429.
4. **BR-WH-04** Saturación: si `count(status in {accepted, processing}) > INGEST_MAX_PENDING (1000)` → 503 `overloaded`, `Retry-After: 30`, y alerta `ingest.shedding` (critical, auto-resolvable).
   - El conteo se cachea 2 s para que no sea una consulta por pedido.
5. **BR-WH-05** Tamaño: cuerpo > 64 KB → 413 `payload_too_large`. Se comprueba con `Content-Length` y también al leer.
6. **BR-WH-06** Firma, si la integración tiene `require_signature`:
   - Cabeceras: `X-WS-Timestamp` (segundos Unix) y `X-WS-Signature: sha256=<hex>`, calculada sobre `HMAC-SHA256(signing_secret, f"{ts}.".encode() + body)`.
   - `|now − ts| > 300 s` → 401 `stale_timestamp`.
   - Firma distinta → 401 `bad_signature`.
   - Firma ya vista (nonce en caché, TTL 600 s) → 401 `replayed`.
   - Si la integración no exige firma pero la envía, también se verifica: una firma inválida nunca se ignora.
7. **BR-WH-07** `Idempotency-Key` obligatoria: 1 a 120 caracteres `[A-Za-z0-9._:-]`. Si falta o es inválida → 400 `idempotency_key_required`.
8. **BR-WH-08** Sobre: JSON objeto con `type` del catálogo, `data` objeto y `callback_url` opcional (validada por SSRF en BR-CB-01). Se ignoran las claves desconocidas (validación tolerante, INT-WHK-04). Si no → 422 `invalid_envelope` con la lista de errores.
9. **BR-WH-09** Idempotencia:
   - Si ya existe `(integration, key)` → 200 con el mismo `request_id` y estado actual. **No** se compara el cuerpo.
   - Si la clave existe con un `type` distinto → 409 `idempotency_conflict`.
10. **BR-WH-10** Aceptación: crea `InboundRequest(accepted)`, encola `process_inbound` en la cola `ingest` tras el commit y responde 202 `{request_id, status, status_url}`. No hay llamadas externas dentro de la petición (NFR-A1-02).
11. **BR-WH-11** Si el broker no responde al encolar, el pedido queda `accepted` y se genera la alerta `broker.down`. El barrido `requeue_stale_inbound` (cada 60 s) reencola los pedidos `accepted` con más de 60 s. La respuesta sigue siendo 202: el pedido no se pierde.
12. **BR-WH-12** `GET /hooks/requests/{request_id}/` exige el scope `requests:read` y solo muestra pedidos de la misma integración (si no → 404, no 403). Devuelve `{request_id, type, status, result, error_code, received_at, finished_at, callback_status}`.

## Procesamiento (BR-PR)
- **BR-PR-01**: `process_inbound` toma el pedido con `select_for_update(skip_locked)`. Si ya está `done` o `failed` no hace nada (at-least-once en la cola, efecto una sola vez). Si no, lo pasa a `processing` y suma `attempts`.
- **BR-PR-02**: un error transitorio (Wuala 5xx o timeout, bulkhead lleno, breaker abierto) se reintenta con full jitter: hasta 3 intentos, base 1 s, tope 30 s. Al agotarse → `failed`, `error_code = upstream_unavailable` y alerta.
- **BR-PR-03**: un error permanente (validación, contrato inexistente o deshabilitado, datos inválidos) → `failed` sin reintento, con `error_code` explícito.
- **BR-PR-04**: al terminar en `done` o `failed`, si hay `callback_url` → `callback_status = pending` y se encola `deliver_callback`.

### Handlers por tipo
| type | data obligatoria | Efecto | result |
|---|---|---|---|
| `contract.validate` | `contract` (clave), `input` (objeto) | BR-CT-* sin ejecutar | `{validation_id, status, violations, facts_summary}` |
| `contract.execute` | `contract`, `input` | BR-CT-* y BR-EX-* | lo anterior más `{execution, correction_id?, conversation_id?}` |
| `conversation.open` | `customer.name`, `message`; opcionales `customer.email/phone/external_id` y `priority` (1-5) | BR-CO-01 | `{conversation_id}` |
| `note.create` | `conversation_id`, `body` (≤ 2000) | nota interna por `services.post_internal_note` | `{message_id}` |
| `alert.raise` | `kind` (≤ 40), `severity`, `message` (≤ 300); opcional `data` | `raise_alert(source="integration:<id>")`, no auto-resolvable | `{alert_id, count}` |

- **BR-CO-01** `conversation.open`:
  - Crea el `Customer` y la conversación por `services.open_conversation` y publica el `message` inicial como mensaje del cliente.
  - Escala directo a la cola (`services.escalate`, sin bot) con el motivo "Abierto desde <integración>" y la prioridad enviada (por defecto 3).
  - Registra el evento `integration.opened` en la línea de tiempo.
- **BR-NT-01** `note.create` sobre una conversación inexistente → `failed` `conversation_not_found`. Sobre una conversación cerrada se permite (es solo una nota interna).

## Contratos (BR-CT)
- **BR-CT-01**: se resuelve la versión `enabled` de la clave. Si no existe o no está habilitada → `contract_not_found` (404 en la API; `failed` en el webhook).
- **BR-CT-02**: `input` se valida contra `input_schema`. Si es inválido → `status = invalid` con violaciones `{code: "input.<keyword>", path, message}`, **sin** llamar a Wuala.
- **BR-CT-03**: los lookups se ejecutan en orden, con `params` renderizados sobre `input`.
  - Solo operaciones GET: `retry_reads`, breaker y bulkhead del proveedor `wuala`.
  - Un 404 deja el hecho en `None`, no es error.
  - Un error transitorio agotado → `status = error`, `error_code = wuala_unavailable`.
- **BR-CT-04**: se evalúan **todas** las precondiciones, sin cortar en la primera, para devolver la lista completa de motivos. `valid` si todas se cumplen; `invalid` en otro caso.
- **BR-CT-05**: presupuesto de 5 s en `POST /contracts/{key}/validate` desde la consola o la API.
  - Si los lookups no terminan dentro del presupuesto → se responde 202 `{validation_id, status: "pending"}` y la validación sigue en la cola `ingest`.
  - El presupuesto se controla con el `timeout` del cliente: cada lookup recibe `min(timeout, presupuesto restante)`.
  - Por webhook siempre es asíncrono (BR-WH-10).
- **BR-CT-06**: cada validación se guarda (`ContractValidation`) con su duración. `status = error` genera la alerta `contract.error` (warning).
- **BR-CT-07**: la definición se valida al guardar:
  - `input_schema` es un esquema válido.
  - Las precondiciones pasan `validate_conditions` y además tienen `code` y `message`.
  - Los lookups apuntan a operaciones GET existentes en el spec.
  - `action_operation` es no-GET y existe en el spec.
  - Las plantillas solo referencian `input.*` o hechos declarados.
  - Si algo falla → no se guarda (400 con detalle).

### Contrato `order.cancel` (v1, Q1 = A, Q3 = A)
```yaml
input_schema: {type: object, required: [order_id], additionalProperties: false,
               properties: {order_id: {type: string, pattern: "^[A-Za-z0-9-]{3,40}$"},
                            reason: {type: string, maxLength: 300}}}
lookups:
  - {name: order,  operation: getOrder,             params: {orderId: "{input.order_id}"}}
  - {name: grilla, operation: getGrillaManagement,  params: {orderId: "{input.order_id}"}}
preconditions:
  - {fact: order,                   op: exists,                                  code: order.not_found,        message: "El pedido no existe en Wuala."}
  - {fact: order.status,            op: not_in, value: [delivered, cancelled],   code: order.not_cancellable,  message: "El pedido ya fue entregado o cancelado."}
  - {fact: order.issue,             op: ne,     value: technical,                code: order.technical_issue,  message: "El pedido tiene una incidencia técnica abierta."}
  - {fact: grilla.managed_by_wualer, op: ne,    value: true,                     code: order.managed_by_wualer, message: "El wualer ya gestionó este pedido en la grilla."}
action_operation: cancelOrder
action_params: {orderId: "{input.order_id}"}
action_body:   {reason: "{input.reason}"}
requires_approval: true
```

### Contrato `order.change_slot` (v1, Q2 = A, Q3 = A)
```yaml
input_schema: {type: object, required: [order_id, slot], additionalProperties: false,
               properties: {order_id: {type: string, pattern: "^[A-Za-z0-9-]{3,40}$"},
                            slot: {enum: [morning, afternoon, evening]}}}
lookups: (los mismos que order.cancel)
preconditions:
  - {fact: order,                    op: exists,                    code: order.not_found,         message: "El pedido no existe en Wuala."}
  - {fact: order.status,             op: eq, value: in_progress,    code: order.not_in_progress,   message: "Solo se cambia la franja de pedidos en curso."}
  - {fact: order.slot,               op: ne, value: "{input.slot}", code: slot.unchanged,          message: "La franja pedida es la misma que la actual."}
  - {fact: grilla.managed_by_wualer, op: ne, value: true,           code: order.managed_by_wualer, message: "El wualer ya gestionó este pedido en la grilla."}
action_operation: changeOrderSlot
action_params: {orderId: "{input.order_id}"}
action_body:   {slot: "{input.slot}"}
requires_approval: false
```
La franja válida la garantiza el `input_schema` (enum), así que no se repite como precondición.

## Ejecución (BR-EX)
- **BR-EX-01**: `execute` siempre valida primero. Si el resultado no es `valid`, nunca ejecuta: devuelve la validación con `execution = none`.
- **BR-EX-02**: `idempotency_key` de la ejecución:
  - Por webhook: `wh:<integration>:<Idempotency-Key>`.
  - Por la consola: cabecera `Idempotency-Key` obligatoria.
  - Si la clave se repite, se devuelve la misma `ContractValidation` y su estado, sin volver a validar.
- **BR-EX-03** (`requires_approval`, Q4 = A): se obtiene el caso.
  - Si viene `conversation_id` se usa ese caso.
  - Si no, se crea uno de origen integración (BR-CO-01), con mensaje "Solicitud de <contrato> para el pedido <order_id>".
  - Se crea `Correction(status=proposed, rule_name="contract:<key>@v<n>", operation_id=action_operation, params/body renderizados, facts, idempotency_key="ctr:<validation_public_id>")`.
  - Se escala con el motivo "Aprobación requerida: <título>" (nivel 2, prioridad 2) y la validación queda en `execution = pending_approval`.
  - El agente aprueba o rechaza con el flujo actual, sin cambios. Al terminar la `Correction` (`executed`, `failed` o `rejected`), un hook actualiza `execution`, completa el `InboundRequest` (`done` con el resultado) y dispara su callback.
  - Mientras tanto, el `InboundRequest` queda en `processing`, con `result.execution = pending_approval`. No cuenta para la saturación: el conteo excluye los `pending_approval`.
- **BR-EX-04** (sin aprobación): se ejecuta `action_operation` por `OpenAPIClient.call(..., idempotency_key=...)`, con breaker y bulkhead pero **sin** reintento de escritura (regla existente).
  - Éxito → `executed`.
  - Fallo → `failed` y alerta `contract.execution_failed` (warning).
  - Si hay caso asociado, se deja una nota interna con el resultado.
- **BR-EX-05**: una `Correction` en `running` jamás se reejecuta (regla existente).

## Callbacks (BR-CB)
- **BR-CB-01** (SSRF):
  - Esquema `https` obligatorio en producción; en local se permite `http`.
  - Host resuelto: se rechaza si **cualquier** IP es privada, loopback, link-local, multicast, reservada o no especificada. IPv4-mapped en IPv6 se normaliza.
  - Se conecta a la IP validada (sin segunda resolución), sin seguir redirecciones, con `timeout` de 5 s y respuesta máxima de 64 KB.
  - En local se puede permitir una lista explícita (`CALLBACK_ALLOW_HOSTS`, p. ej. `127.0.0.1` para el smoke). En producción esa lista se ignora.
- **BR-CB-02**: el cuerpo es `{request_id, type, status, result, error_code, finished_at}` con las cabeceras `X-WS-Timestamp`, `X-WS-Signature` (secreto de la integración) y `X-WS-Request-Id`.
- **BR-CB-03**: cuenta como entregado cualquier 2xx. Ante 429, 5xx o error de red se reintenta con full jitter: 5 intentos, base 2 s, tope 60 s. Otro 4xx → `exhausted` sin reintentos (el destino rechazó).
- **BR-CB-04**: `exhausted` genera la alerta `callback.exhausted` (warning, source `integration:<id>`). El resultado sigue disponible por GET.

## Alertas (BR-AL)
- **BR-AL-01** Catálogo inicial:

| kind | Severidad | Auto-resolvable | Se resuelve cuando |
|---|---|---|---|
| `circuit.open` | critical | sí | el breaker del proveedor vuelve a `closed` |
| `broker.down` | critical | sí | el siguiente `safe_delay` tiene éxito |
| `ingest.shedding` | critical | sí | pendientes < 80 % del umbral |
| `conversations.stuck` | warning | sí | el barrido no encuentra casos atascados |
| `contract.error` | warning | no | manual |
| `contract.execution_failed` | warning | no | manual |
| `callback.exhausted` | warning | no | manual |
| `external.*` (`alert.raise`) | la enviada | no | manual |

- **BR-AL-02** Deduplicación:
  - Hay como máximo una alerta no resuelta por `fingerprint`.
  - Si se repite: `count += 1` y `last_seen = now`. Si estaba `acked` y la severidad sube, vuelve a `open`.
  - Si estaba `resolved`, se crea una nueva.
- **BR-AL-03** Notificación:
  - WS `alert` a `AGENTS_GROUP` cuando se crea, se repite, se reconoce o se resuelve. La consola deduplica por id.
  - Slack solo si la severidad es warning o mayor, `SLACK_ALERT_WEBHOOK_URL` está configurada y (`notified_at` es nulo o `now − notified_at ≥ 5 min`). Así se manda un aviso por ventana de silencio, con el contador acumulado.
  - Sin URL de Slack no se intenta nada y no es un error.
- **BR-AL-04**: las alertas auto-resolvables las cierra el propio sistema al detectar la condición inversa, con `resolved_by` nulo. No se reabren por ruido: la condición tiene que repetirse para crear una nueva.
- **BR-AL-05**: `ack` y `resolve` los hace cualquier agente autenticado y quedan auditados. Resolver una alerta auto-resolvable a mano está permitido; si la condición persiste, se crea otra.
- **BR-AL-06**: el mensaje y los datos nunca incluyen tokens, secretos ni payloads completos (solo ids y códigos). `data` se trunca a 4 KB.

## Retención (BR-RT, Q9 = A)
- **BR-RT-01**: la tarea diaria `purge_integration_data` vacía `payload`, `result`, `input` y `facts` de los `InboundRequest` y `ContractValidation` con más de 30 días (`RETENTION_DAYS`), y fija `purged_at`.
  - Trabaja en lotes de 500 con `update()` (sin cargar objetos).
  - Conserva los metadatos.
- **BR-RT-02**: las alertas resueltas se borran a los 90 días. Las abiertas nunca se purgan.

## Errores de la API v1 (catálogo)
Envelope único: `{"error": {"code": "<code>", "message": "<texto>", "details": {...}?}}`, con `X-Request-ID` en la respuesta.

| HTTP | code |
|---|---|
| 400 | `idempotency_key_required`, `invalid_expiry`, `invalid_definition` |
| 401 | `invalid_token`, `stale_timestamp`, `bad_signature`, `replayed` |
| 403 | `insufficient_scope`, `forbidden` |
| 404 | `not_found`, `contract_not_found` |
| 409 | `idempotency_conflict` |
| 413 | `payload_too_large` |
| 422 | `invalid_envelope`, `invalid_input` |
| 429 | `rate_limited` |
| 503 | `overloaded` |
