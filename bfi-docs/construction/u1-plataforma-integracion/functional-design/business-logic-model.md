# Modelo de lógica de negocio: U1 Plataforma de integración

## 1. Ingesta del webhook (S-1)

```mermaid
sequenceDiagram
    autonumber
    participant X as Sistema externo
    participant V as POST /api/v1/hooks/inbound/
    participant DB as Postgres
    participant Q as Celery (ingest)
    participant W as process_inbound
    participant H as Handler por type
    participant CB as deliver_callback (callbacks)
    X->>V: Bearer + Idempotency-Key [+ X-WS-Timestamp/Signature] + sobre
    V->>V: token (prefijo + hash) → scope → rate → saturación → tamaño → firma/nonce → sobre
    alt clave ya existe
        V-->>X: 200 {request_id, status}
    else nueva
        V->>DB: INSERT InboundRequest(accepted)
        V-->>X: 202 {request_id, status_url}
        DB-->>Q: on_commit → safe_delay(process_inbound)
    end
    Q->>W: request_id
    W->>DB: SELECT … FOR UPDATE SKIP LOCKED → processing
    W->>H: handle(req)
    alt éxito
        H-->>W: result
        W->>DB: done + result
    else transitorio
        W->>Q: retry (full jitter, ≤3)
    else permanente o agotado
        W->>DB: failed + error_code (+ alerta)
    end
    opt callback_url
        W->>CB: safe_delay(deliver_callback)
        CB->>X: POST firmado (SSRF-safe, ≤5 intentos)
    end
```

**Casos límite**:
- Dos pedidos simultáneos con la misma clave: la `UniqueConstraint` gana. El perdedor captura `IntegrityError`, relee el pedido y responde 200.
- Si el worker muere en `processing`, el barrido `requeue_stale_inbound` reencola los pedidos `processing` con más de 5 min sin `finished_at`. BR-PR-01 garantiza el efecto una sola vez para los handlers idempotentes. `conversation.open` usa `client_msg_id = request_id` para no duplicar el mensaje.
- Si el broker está caído al aceptar: 202 igualmente, alerta `broker.down` y reencolado por el barrido (BR-WH-11).

## 2. Validación y ejecución por contrato (S-2)

```mermaid
flowchart TD
    A[validate key, input] --> B{contrato enabled?}
    B -- no --> E1[contract_not_found]
    B -- sí --> C{input cumple input_schema?}
    C -- no --> I1[invalid: violaciones input.*<br/>sin llamar a Wuala]
    C -- sí --> D[lookups GET<br/>retry_reads + breaker + bulkhead<br/>404 → hecho None]
    D -- transitorio agotado --> ER[error: wuala_unavailable<br/>alerta contract.error]
    D -- presupuesto agotado (API) --> P[202 pending → continúa en ingest]
    D --> F[evaluar TODAS las precondiciones]
    F -- alguna falla --> I2[invalid + lista de violaciones]
    F -- todas ok --> V[valid]
    V --> X{¿execute?}
    X -- no --> R[ContractValidation guardada]
    X -- sí --> Y{requires_approval?}
    Y -- sí --> Z[caso existente o nuevo<br/>Correction proposed<br/>escalar nivel 2<br/>execution = pending_approval]
    Z --> AP[Agente aprueba/rechaza<br/>flujo actual]
    AP --> HK[hook: actualizar execution<br/>completar InboundRequest + callback]
    Y -- no --> EX[cancelOrder/changeOrderSlot<br/>con idempotency_key, sin reintento]
    EX -- ok --> OK[executed + nota en caso]
    EX -- falla --> KO[failed + alerta contract.execution_failed]
```

**Ejemplos con el mock de Wuala** (`mock_transport`):

| Entrada | Resultado |
|---|---|
| `order.cancel {order_id:"A1235"}` | valid (en curso, sin incidencia, grilla impar → no gestionado) → approval |
| `order.cancel {order_id:"A1234"}` | invalid `order.managed_by_wualer` (último dígito par) |
| `order.cancel {order_id:"AD125"}` | invalid `order.not_cancellable` (entregado) |
| `order.cancel {order_id:"AT125"}` | invalid `order.technical_issue` |
| `order.cancel {order_id:"X125"}` | invalid: solo `order.not_found` (con valores None, `ne` y `not_in` dan verdadero; por eso la condición `exists` va primero) |
| `order.cancel {order_id:"ERR1"}` | error `wuala_unavailable` |
| `order.change_slot {order_id:"A1235", slot:"evening"}` | valid → ejecuta directamente |
| `order.change_slot {order_id:"A1235", slot:"morning"}` | invalid `slot.unchanged` |
| `order.change_slot {order_id:"A1235", slot:"night"}` | invalid `input.enum` (sin llamar a Wuala) |

> Nota sobre BR-CT-04 con un pedido inexistente: `lookup` devuelve None, y `ne`/`not_in` con None dan `True`. Por eso el pedido inexistente produce exactamente una violación, `order.not_found`, que es el mensaje correcto para el cliente. Lo cubrirá un test explícito.

## 3. Alertas (S-3)

```mermaid
stateDiagram-v2
    [*] --> open: raise_alert (huella nueva)
    open --> open: repetición (count+1, last_seen)
    open --> acked: ack (agente)
    acked --> open: repetición con severidad mayor
    acked --> acked: repetición (count+1)
    open --> resolved: resolve (agente) | condición inversa (auto)
    acked --> resolved: resolve | condición inversa (auto)
    resolved --> [*]
    note right of resolved: una nueva repetición crea otra Alert
```

Disparadores y resolución automática:
- `resilience.on_breaker_open(provider)` → `circuit.open`. La transición half-open → closed llama a `on_breaker_close` y resuelve la alerta.
- `dispatch.on_broker_down` → `broker.down`. El siguiente `safe_delay` exitoso la resuelve, con un chequeo barato en memoria que solo toca la BD si hay alerta abierta.
- `check_capacity()` dispara y resuelve `ingest.shedding` (con la histéresis del 80 %).
- `escalate_stuck_conversations` → `conversations.stuck` si encontró casos; si encontró 0, la resuelve.

## 4. Estados de InboundRequest

```mermaid
stateDiagram-v2
    [*] --> accepted: 202
    accepted --> processing: worker
    processing --> done: handler ok
    processing --> failed: permanente | agotado
    processing --> processing: reintento transitorio
    processing --> done: aprobación resuelta (hook Correction)
    accepted --> accepted: reencolado por barrido (broker caído)
    done --> [*]
    failed --> [*]
```

## 5. Ciclo de vida del token

```mermaid
stateDiagram-v2
    [*] --> active: issue (scopes, expires ≤365d)
    active --> grace: rotate (grace_until = +24h)
    grace --> inactive: now ≥ grace_until
    active --> inactive: revoke | now ≥ expires_at
    grace --> inactive: revoke
    inactive --> [*]
```

## 6. Flujos de datos y persistencia

| Paso | Lee | Escribe | Transacción |
|---|---|---|---|
| Aceptar webhook | IntegrationToken (por prefijo), conteo de pendientes (caché 2 s) | InboundRequest | atómica; encolado en `on_commit` |
| Procesar | InboundRequest (lock) | estado, resultado, ContractValidation, Conversation, Correction | una por handler; efectos externos fuera de la transacción del lock |
| Lookups | API Wuala (GET) | – | fuera de transacción (sin I/O con locks abiertos) |
| Ejecutar | Correction (lock, regla existente) | Correction, ContractValidation | existente |
| Callback | InboundRequest | callback_status, intentos | corta |
| Alertas | Alert (lock por huella) | Alert | atómica; WS y Slack en `on_commit` |
| Purga | por lotes de 500 | `update()` a vacío | una por lote |

## 7. Trazabilidad de U1

| Requisito | Reglas |
|---|---|
| FR-01 | BR-TK-01..08 |
| FR-02 | BR-WH-01..12, BR-PR-*, handlers |
| FR-03 | BR-CT-01..07, contratos v1, BR-EX-01..05 |
| FR-04 | BR-CB-01..04 |
| FR-05 | BR-PR-02, BR-CB-03 (full jitter), bulkhead en BR-CT-03/BR-EX-04 |
| FR-06 | BR-AL-01..06 |
| SEC-A1-01 | BR-TK-01, 02, 06 |
| SEC-A1-02 | BR-WH-01..09 |
| SEC-A1-03 | BR-CB-01 |
| SEC-A1-06 | BR-TK-08 |
| SEC-A1-07 | BR-TK-08, BR-AL-05 |
