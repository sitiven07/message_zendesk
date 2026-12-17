# Plan de Generación de Código — wuala-support-hardening

> **Fuente única de verdad** para la Code Generation de esta unidad. Raíz del código: `c:/Users/sopor/OneDrive/Desktop/liquidador/wuala-support/` (brownfield: se modifica en su sitio y nunca se crean duplicados `*_new`).

## Contexto de la unidad
- **Requisitos cubiertos**: RF-01..08, RNF-01..06 (`inception/requirements/requirements.md`), BR-01..32 (`functional-design/business-rules.md`) y NFR-* (`nfr-requirements/`).
- **Dependencias externas**: API Wuala (mock en local), Anthropic (opcional; desactivado por defecto).
- **Contratos que se mantienen**: protocolo WS, endpoints REST y textos del bot (P10).
- **Entidades de BD**: `Correction` (+`idempotency_key`) y tablas de `django-otp`. Migraciones solo aditivas.
- **Validación local**: entorno virtual en el scratchpad (fuera del proyecto) y `npm install` en el workspace (`node_modules/` ignorado).

## Gate AGATE compilado (`wuala-support/infra/ci/architecture-gate.sh`)
Checks bloqueantes de las capas activas: DJ-SEC-01, 02, 03, 04, 07 · DJ-ASYNC-02, 04, 05 · DJ-MODEL-02 · AIN-RES-02 · INT-OUT-01, 02, 03 · FE-QA-06 (adaptado: cobertura de ramas del 100 % en `messages.ts` y `store.ts`).
Checks de revisión (checklist humana): AIN-RES-01, AIN-RES-03.
No compilados (capa OFF o N/A): DJ-ARCH-*, DJ-API-*, AIN-QUEUE/WORK/OPS/INFRA-*, INT-WHK-*, INT-PAY-*, FE-ARCH-*. DJ-SEC-06 es N/A (sin webhooks).
Cada check scoped falla si su objetivo no existe (AGATE-03). **G1** se ejecuta tras cada bloque, **G2** antes de la puerta (salida en `audit.md`) y **G3** como job de `.gitlab-ci.yml`.

## Pasos

### Bloque 0 — Respaldo
- [x] **Paso 1**: copiar `wuala-support/` completo (sin `node_modules`) a `liquidador/wuala-support.bak-20261216/` (P9). Verificar el conteo de archivos.

### Bloque 1 — Tooling base del backend (RNF-06, SECURITY-10, DJ-ASYNC-05)
- [x] **Paso 2**: crear `backend/requirements.in` (rangos acotados + `django-otp`, `qrcode`) y `backend/requirements-dev.in` (`-c requirements.txt`, pytest*, hypothesis, ruff, pip-tools, pip-audit, coverage, cyclonedx-bom). Generar los locks `requirements.txt` y `requirements-dev.txt` con `pip-compile --generate-hashes`.
- [x] **Paso 3**: crear `backend/pyproject.toml` (ruff: reglas E, F, I, B, UP, DJ, S básicas; pytest migrado desde `pytest.ini`, que se elimina para no duplicar).
- [x] **Paso 4**: `ruff format` + `ruff check --fix` sobre el backend existente (solo formato y lint, sin cambios de comportamiento). Correr pytest: debe seguir con 19 passed.

### Bloque 2 — Configuración y seguridad (RF-01.2, RF-08, RNF-01, NFR-S1..S14, DJ-SEC-*)
- [x] **Paso 5**: `backend/config/settings.py`: `DJANGO_ENV` (`local`/`production`); `DEBUG` False por defecto; `SECRET_KEY` obligatoria fuera de local; `ALLOWED_HOSTS`/CORS/`CSRF_TRUSTED_ORIGINS` sin comodines; bloque de producción (SSL redirect, HSTS, cookies, proxy header, nosniff, X-Frame DENY, Referrer-Policy); `AUTH_PASSWORD_VALIDATORS`; `DATA_UPLOAD_MAX_MEMORY_SIZE`; throttles; `EXCEPTION_HANDLER`; `django_otp` + `ADMIN_REQUIRE_MFA`; `SUPPORT["STUCK_ESCALATE_SECONDS"]` y la tarea beat del barrido; `INTEGRATIONS` + `WUALA_API_RATE`, `CB_FAILURES`, `CB_COOLDOWN`, `READ_RETRIES`.
- [x] **Paso 6**: crear `backend/config/logging.py` (JsonFormatter, RedactFilter, `request_id` en contextvar) y `backend/config/middleware.py` (RequestIdMiddleware, SecurityHeadersMiddleware con CSP). Señales de Celery (`before_task_publish`/`task_prerun`) para propagar `request_id`.
- [x] **Paso 7**: crear `backend/config/exceptions.py` (handler global de DRF: 500 genérico + log; 401/403/429 al logger `security`) y `backend/config/health.py` (readiness BR / RF-08). Actualizar `config/urls.py` (`/api/health/ready/`, admin OTP condicional).
- [x] **Paso 8**: `apps/accounts/urls.py` + `throttles.py`: throttle de login por IP y por username, y log `security` en los fallos (BR-30).
- [x] **Paso 9**: `ws_auth.py`/`consumers.py`: log `security` cuando se rechaza un WS (4401), límite de 64 KB por frame (NFR-S12).
- [x] **Paso 10**: `seed_support.py`: bloquear `--demo` con `DEBUG=False` salvo `--allow-demo-in-production` (BR-32).
- [x] **Paso 11**: `settings_test.py`: `DJANGO_ENV=local`, `SECRET_KEY` de test, MFA off, compatible con los nuevos settings.

### Bloque 3 — Resiliencia de integraciones (RF-03, RF-06, BR-02..05, INT-OUT-01..04)
- [x] **Paso 12**: crear `backend/apps/integrations/resilience.py`: `RateLimiter` (ventana fija en caché), `CircuitBreaker` (closed/open/half_open en caché), `retry_reads()` (backoff + jitter + `Retry-After`, tope 5 s), excepciones `CircuitOpen`, `RateLimited` y `TransientError`.
- [x] **Paso 13**: `openapi.py`: `OpenAPIClient` como context manager (`close()`), `timeout=` explícito en cada construcción, clasificación 429/5xx → transitorio, integración del rate limiter y el circuit breaker por proveedor, reintento **solo en GET**, cabecera `Idempotency-Key` opcional. `ai.py`: `httpx.Client(timeout=…)` en un context manager + circuit breaker `anthropic`.
- [x] **Paso 14**: modelo `Correction.idempotency_key` + migración aditiva `0002_correction_idempotency_key`.

### Bloque 4 — Tareas resilientes (RF-02, RF-01.3, RF-03, BR-01..07, DJ-ASYNC-03/04, AIN-RES-01..03)
- [x] **Paso 15**: crear `backend/apps/conversations/dispatch.py`: `safe_delay(task, *args, on_fail)` (captura los errores del broker, registra y escala) y `escalate_stuck(conversation_id, seq, state, reason)`.
- [x] **Paso 16**: `knowledge/tasks.py`: `generate_ai_answer` con `autoretry` controlado (`self.retry`, máx. 2, backoff + jitter); agotado → `escalate_stuck`. `engine._dispatch_ai/_dispatch_operation` usan `safe_delay`.
- [x] **Paso 17**: `integrations/tasks.py`: `run_operation` con persistencia de la intención (`get_or_create` por `idempotency_key`, estado `running` antes de la escritura), continuación desde el estado persistido, huérfano → `failed` + escalar, `CircuitOpen` → escalar, cliente en `with`; `execute_correction` con `Idempotency-Key` y cliente en `with`; reintento de tarea solo para errores inesperados; agotado → `escalate_stuck`. Se deja de usar `services._store_message` desde fuera: se expone `services.post_internal_note()`.
- [x] **Paso 18**: `conversations/tasks.py`: nueva `escalate_stuck_conversations` (beat cada 30 s, BR-01).

### Bloque 5 — Validación (RF-04, RF-05, BR-10..22, SECURITY-05)
- [x] **Paso 19**: `conversations/views.py`: `ListQuerySerializer`/`MessagesQuerySerializer` para `limit`/`before`/`status`/`q` (400 si no son válidos).
- [x] **Paso 20**: `consumers.py`: helper `_int_arg()` → `ServiceError("invalid")`; validación de `client_msg_id` (regex, 64) y `value` (120); `to_level` de 1 a 3.
- [x] **Paso 21**: `engine._on_csat`: parseo seguro de 1 a 5 (BR-11).
- [x] **Paso 22**: crear `backend/apps/integrations/schemas.py` (validadores de Condition, FactSpec, placeholders y operationId contra el spec) y conectarlo en `CorrectionRule.clean()`, `Topic.clean()` y los serializers de `knowledge/views.py` (BR-20..22).

### Bloque 6 — Tests del backend (RNF-04, PBT-02/03/07/08/09/10)
- [x] **Paso 23**: `tests/test_resilience.py`: rate limiter, circuit breaker (transiciones), `retry_reads` con 503→200, 429 con `Retry-After`, sin reintento en POST.
- [x] **Paso 24**: `tests/test_tasks_resilience.py`: IA que falla → escala; `run_operation` con un error inesperado → escala; **reentrega sin doble escritura** (contador del mock); huérfano `running` → `failed` + escala; barrido > 60 s escala y < 60 s no; broker caído (`safe_delay`) → escala sin excepción al cliente; `Idempotency-Key` enviado.
- [x] **Paso 25**: `tests/test_validation.py`: REST 400 (`limit=abc`, `limit=0`, `before=x`, `status=foo`); WS `ack invalid`; CSAT `csat:99`/`csat:abc`; esquema de reglas (válidas/inválidas, la semilla pasa); readiness 200; cabeceras de seguridad presentes; throttle de login; settings de producción (`check --deploy` sin avisos) en un subproceso; seed demo bloqueado.
- [x] **Paso 26**: `tests/test_properties.py` (Hypothesis, perfil con semilla, separado de los tests de ejemplo): propiedades de `render`, `lookup`, `condition_ok`, `normalize`, `_match_option` y el esquema (functional-design §7).

### Bloque 7 — Frontend (RNF-04, FE-QA-01/02/05/06, PBT)
- [x] **Paso 27**: raíz: `vitest.config.ts` (workspace único, cobertura v8 con umbral del 100 % de ramas para `messages.ts` y `store.ts`), `eslint.config.js`, `.prettierrc`, scripts `test`, `lint`, `format:check` y `typecheck` en `package.json`; devDependencies (vitest, @vitest/coverage-v8, fast-check, msw, eslint, typescript-eslint, eslint-plugin-react-hooks, prettier). `npm install` → `package-lock.json` actualizado.
- [x] **Paso 28**: tests: `packages/support-sdk/src/messages.test.ts` (ejemplos), `messages.properties.test.ts` (fast-check), `socket.test.ts` (FakeWebSocket: ack/timeout/outbox/reconexión/4401 fatal/pong); `apps/agent-desk/src/store.test.ts` (todas las ramas del reducer y los selectores); `apps/agent-desk/src/api.test.ts` (MSW: 200, 400, 401 con refresh correcto o fallido, 500, payload corrupto).
- [x] **Paso 29**: `prettier --write` + `eslint --fix` (solo formato y lint, sin cambiar comportamiento); CSP y cabeceras en `apps/widget/nginx.conf` y `apps/agent-desk/nginx.conf`; Dockerfiles con tags fijos (SECURITY-10).

### Bloque 8 — Operación local, smoke y CI (RF-01, RF-07, RNF-06)
- [x] **Paso 30**: `.env.local.example` (perfil de desarrollo), `scripts/dev.ps1` y `scripts/dev.sh` (setup / run backend+widget+desk), `Makefile` (`dev-setup`, `dev`, `test`, `lint`, `smoke`, `gate`). `docker-compose.yml`: añadir `DJANGO_ENV`/`SECRET_KEY` de demo explícitos y la imagen de redis/rabbit con tag fijo, para que siga arrancando con los settings seguros.
- [x] **Paso 31**: `scripts/smoke_e2e.py`: levanta uvicorn (puerto libre, BD SQLite temporal, migrate + seed demo) y ejecuta los escenarios 1-7 de RF-07 por HTTP y WS (cliente + agente); el escenario 8 (URLs de las SPAs) lo comprueba con `vite preview` en Build & Test.
- [x] **Paso 32**: `.gitlab-ci.yml` (lint → test → build → security con pip-audit, npm audit y SBOM CycloneDX + job `architecture-gate` G3); `.gitignore` (+`dump.rdb`, `.env.local`, `.venv`, `coverage`, `*.sqlite3`); eliminar `dump.rdb`; README (modo local sin Docker, variables de producción, checklist de despliegue de seguridad N/A, CI).
- [x] **Paso 33**: compilar `infra/ci/architecture-gate.sh` (checks de arriba; POSIX + python3; < 10 s; exit 0/1).

### Bloque 9 — Verificación G2
- [x] **Paso 34**: ejecutar el gate + pytest completo + Vitest + linters + `tsc`; anexar las salidas a `audit.md`; corregir hasta que esté verde. Resumen en `bfi-docs/construction/wuala-support-hardening/code/code-summary.md`.

## Trazabilidad (requisito → pasos)
| Requisito | Pasos |
|---|---|
| RF-01 local sin Docker | 5, 11, 15, 30 |
| RF-02 nunca atascado | 15, 16, 17, 18, 24 |
| RF-03 idempotencia | 13, 14, 17, 24 |
| RF-04 entradas | 19, 20, 21, 25 |
| RF-05 esquema de reglas | 22, 25 |
| RF-06 resiliencia HTTP | 12, 13, 23 |
| RF-07 smoke E2E | 31 (+ Build & Test) |
| RF-08 readiness | 7, 25 |
| RNF-01 seguridad | 5-10, 25, 29, 32 |
| RNF-04 calidad / PBT | 2-4, 23-28, 33-34 |
| RNF-06 tooling / CI | 2, 3, 27, 30, 32, 33 |

**Total: 34 pasos en 10 bloques.**
