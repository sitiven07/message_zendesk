# Reglas de Negocio — wuala-support-hardening

## Resiliencia
- **BR-01**: un caso del bot **nunca** debe quedar más de `SUPPORT_STUCK_ESCALATE_SECONDS` (60 s) en `awaiting_ai`/`awaiting_operation`; al superarlo se escala a un humano.
- **BR-02**: las **lecturas** a Wuala se reintentan (máx. 2, backoff + jitter, `Retry-After`); las **escrituras** jamás se reintentan automáticamente.
- **BR-03**: toda escritura en Wuala se persiste como `Correction(running)` con `idempotency_key` **antes** de llamar, y se envía `Idempotency-Key`.
- **BR-04**: una `Correction` en `running` encontrada en una reentrega se marca `failed` ("estado incierto") y el caso se escala; no se vuelve a llamar.
- **BR-05**: si el circuito del proveedor está abierto, el caso se escala de inmediato con el motivo "API de Wuala no disponible".
- **BR-06**: si falla la publicación de una tarea (broker caído), el caso se escala; el mensaje del cliente queda guardado.
- **BR-07**: los resultados tardíos de una tarea cuyo caso ya cambió de estado (`seq` distinto) se descartan (se mantiene).

## Validación de entradas
- **BR-10**: `limit` es un entero de 1 a 200 (por defecto 50); `before` es un entero ≥ 1; `status` es un subconjunto de los estados válidos. Si no se cumple → 400 `{"detail": "..."}`.
- **BR-11**: CSAT válido = entero de 1 a 5 (botón `csat:N` o texto "N"). Si es inválido → se trata como "no calificó" (abre un caso nuevo, comportamiento actual); nunca 500.
- **BR-12**: en los comandos WS, `conversation_id`/`correction_id`/`to_agent_id` deben ser enteros > 0 y `to_level` de 1 a 3. Si no → `ack ok=false code=invalid`.
- **BR-13**: `client_msg_id` ≤ 64 caracteres (`[A-Za-z0-9_-]`); `value` ≤ 120 caracteres; `body` ≤ 4000; `note`/`reason` ≤ 2000 (se mantiene el truncado actual de body y note).
- **BR-14**: `status` de `agent.status` ∈ {online, away, offline} (ya existe).

## Reglas configurables
- **BR-20**: una `CorrectionRule` solo se guarda si `conditions` cumple el esquema Condition, `params`/`body` son dicts con placeholders válidos, `action=api` ⇒ `operation_id` existe en el spec cargado, y `action=redirect` ⇒ `redirect_category` existe.
- **BR-21**: un `Topic.facts` solo se guarda si es una lista de FactSpec con `operation` existente en el spec.
- **BR-22**: la validación aplica igual en el admin (`clean()` del modelo) y en la API (el serializer invoca `full_clean`).

## Seguridad (lo que el dominio exige)
- **BR-30**: `/api/auth/token/` tiene throttle de 5/min por IP y 10/h por usuario. Los fallos se registran en el logger `security` sin la contraseña.
- **BR-31**: el admin de Django exige verificación TOTP cuando `ADMIN_REQUIRE_MFA=1` (por defecto `1` con `DEBUG=0`).
- **BR-32**: `seed_support --demo` se niega a ejecutarse con `DEBUG=False` salvo con `--allow-demo-in-production`.

## Escenarios de abuso considerados (SECURITY-11)
| Abuso | Mitigación |
|---|---|
| Flood de sesiones del widget para inflar la cola | throttle `20/min` por IP (existente) + rate WS por conexión (existente) |
| Fuerza bruta contra el login de agentes | BR-30 + validadores de contraseña |
| Reenviar un `csat:99` o un `value` arbitrario para corromper métricas | BR-11, BR-13 |
| Reglas maliciosas o rotas creadas por un supervisor que tumben el worker | BR-20..22 + BR-01 (si falla, igual escala) |
| Reentrega de Celery que cancele dos veces un pedido | BR-03, BR-04 |
| Usar el endpoint de readiness para reconocer el sistema | respuesta sin versiones ni trazas, solo ok/fail por componente |
