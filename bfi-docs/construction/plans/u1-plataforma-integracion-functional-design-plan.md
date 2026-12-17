# Plan de Functional Design: U1 Plataforma de integración (amendment-1)

**Entrada**: `amendments/amendment-1/requirements.md` (FR-01..06, SEC-A1-01..03, 06, 07) y `application-design/` (C-02..C-06, C-11, S-1..S-3).
**Instrucciones**: responde cada `[Answer]:` y escribe "listo" en el chat. **(Recomendada)** marca la opción que propongo. Son reglas de negocio: tú conoces la operación de Wuala mejor que yo.

## Plan
- [x] Entidades y estados: Integration, IntegrationToken, InboundRequest, Contract, ContractValidation, Alert → `domain-entities.md`
- [x] Máquinas de estado: InboundRequest (accepted → processing → done/failed), Alert (open → acked → resolved), token (activo → en gracia → revocado/vencido)
- [x] Reglas de los contratos `order.cancel` y `order.change_slot` (entrada, lookups, precondiciones, acción, aprobación) → `business-rules.md`
- [x] Reglas del webhook: autenticación, scopes, firma, idempotencia, límites y saturación
- [x] Reglas de alertas: tipos, severidad, deduplicación y cierre
- [x] Flujos de lógica (S-1, S-2, S-3) con errores y casos límite → `business-logic-model.md`
- [x] Catálogo de errores de la API v1 (códigos y mensajes)
- [x] Validar contra la trazabilidad (FR y SEC de U1)

---

## Question 1
¿Qué precondiciones debe cumplir `order.cancel` (cancelar un pedido)?

A) El pedido existe; su estado no es `delivered` ni `cancelled`; no tiene una incidencia técnica abierta (`issue != "technical"`); y el wualer no lo gestionó ya en la grilla (`managed_by_wualer = false`). **(Recomendada)**
B) Solo que exista y no esté `delivered` ni `cancelled`
C) Lo de A, más una ventana de tiempo: no se cancela si faltan menos de X horas para la franja. Indica X. Requiere que Wuala devuelva la fecha y hora del servicio; el mock se ampliaría.
D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2
¿Qué precondiciones debe cumplir `order.change_slot` (cambiar la disponibilidad o franja)?

A) El pedido existe y está `in_progress`; la franja nueva es `morning`, `afternoon` o `evening` y es distinta de la actual; y el wualer no lo gestionó ya en la grilla. **(Recomendada)**
B) Lo de A, sin la condición de la grilla
C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 3
Cuando `execute` pasa la validación, ¿se ejecuta en Wuala directamente o espera la aprobación de un agente?

A) `order.cancel` exige aprobación de un agente, porque es destructiva. `order.change_slot` se ejecuta automáticamente si es válida. Cada contrato tiene su propio interruptor `requires_approval`, editable. **(Recomendada)**
B) Todos exigen aprobación
C) Ninguno exige aprobación (se ejecuta automáticamente si es válido)
D) Other (please describe after [Answer]: tag below)

[Answer]: a

## Question 4
Un pedido externo (p. ej. desde Slack) que necesita aprobación no tiene conversación de chat. ¿Dónde la ve y aprueba el agente?

A) Se crea un caso (conversación) de origen "integración": el cliente se identifica con los datos del pedido y la integración. Queda en la cola con el motivo "Aprobación requerida: <contrato>" y la `Correction` propuesta, y se aprueba con el flujo actual del panel. El resultado vuelve por el callback. **(Recomendada)**
B) Una bandeja separada de "aprobaciones pendientes", sin crear conversación (requiere pantalla nueva y otro modelo)
C) Other (please describe after [Answer]: tag below)

[Answer]: a

## Question 5
¿Qué pasa con `conversation.open` (p. ej. Slack abre un caso a nombre de un cliente)?

A) Se crea la conversación con los datos enviados (nombre, email o teléfono, `external_id`, mensaje inicial y prioridad opcional) y pasa directo a la cola de agentes con el motivo "Abierto desde <integración>", sin bot, porque quien abre desde una herramienta ya es una persona del equipo. **(Recomendada)**
B) Se crea y el bot la atiende como si el cliente escribiera por el widget
C) Other (please describe after [Answer]: tag below)

[Answer]: a

## Question 6
Vigencia y límites de los tokens:

A) Vencimiento por defecto de 90 días (máximo 365; "sin vencimiento" no está permitido). Límite por token de 120 pedidos por minuto. La rotación deja 24 h de gracia al anterior. **(Recomendada)**
B) Sin vencimiento por defecto (solo revocación manual) y 120 por minuto
C) Other (please describe after [Answer]: tag below)

[Answer]: a

## Question 7
Umbral de saturación (load shedding) del webhook:

A) Responder 503 con `Retry-After: 30` cuando haya más de 1000 `InboundRequest` en `accepted` o `processing` (configurable con `INGEST_MAX_PENDING`). Se genera la alerta `ingest.shedding` (critical). **(Recomendada)**
B) Otro umbral (indica el número)
C) Other (please describe after [Answer]: tag below)

[Answer]: aa

## Question 8
¿Cómo se cierran las alertas?

A) Las alertas de condición se resuelven solas cuando la condición desaparece: el circuito vuelve a cerrar, la cola baja del 80 % del umbral, el broker vuelve. Las demás (contrato con error, callback agotado, alerta externa) las reconoce o resuelve un agente. Ventana de silencio de 5 min. **(Recomendada)**
B) Todas se resuelven manualmente
C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 9
¿Cuánto tiempo se guardan los pedidos entrantes y las validaciones?

A) El detalle (payload, hechos, resultado) se guarda 30 días y luego se purga con una tarea diaria. Los metadatos (integración, tipo, estado, tiempos) se conservan, porque alimentan la analítica de U4. **(Recomendada)**
B) Todo se guarda indefinidamente
C) Otro plazo (indica los días)
D) Other (please describe after [Answer]: tag below)

[Answer]: a
