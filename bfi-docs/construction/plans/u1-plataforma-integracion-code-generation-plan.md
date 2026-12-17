# Plan de Code Generation: U1 Plataforma de integración

> **Este plan es la única fuente de verdad de la generación de U1.** Se ejecuta paso a paso y cada casilla se marca al terminar. El código vive en `wuala-support/` (brownfield, se modifica en su sitio) y nunca en `bfi-docs/`.

## Contexto de la unidad
- **Requisitos**: FR-01..06, SEC-A1-01/02/03/06/07, NFR-A1-02/04/05/06/09 y NFR-R/D/S/M/O de U1.
- **Diseño**: `u1-plataforma-integracion/functional-design/`, `nfr-requirements/` y `nfr-design/`.
- **Depende de** la base actual: `conversations.services`, `dispatch`, `resilience`, `openapi`, `rules`, `Correction` y `mock_transport`.
- **Interfaces que se congelan al cerrar U1** (las consumen U2 y U3):
  - API `/api/v1/integrations`, `/hooks`, `/contracts`, `/alerts`, `/ops/metrics`.
  - Evento WS `alert`.
  - `handlers.register`.
  - `for_provider()` → `(limiter, breaker, bulkhead)`.
- **Entidades propias**: Integration, IntegrationToken, InboundRequest, Contract, ContractValidation y Alert.
- **Compatibilidad (P10)**: la API actual, el protocolo WS, los textos del bot y las firmas públicas existentes se mantienen. Los 93 tests de pytest, los 57 de Vitest y los 7 escenarios del smoke deben seguir en verde.

## Pasos

### A. Dependencias y configuración
- [x] **Paso 1**: `backend/requirements.in`: añadir `jsonschema>=4.23,<5`, `drf-spectacular>=0.28,<0.31` y `cryptography>=44,<52`. Regenerar `requirements.txt` y `requirements-dev.txt` con uv universal y hashes (el mismo comando del Makefile), e instalar en `.venv` con `--require-hashes`.
- [x] **Paso 2**: `config/settings.py`:
  - Añadir las apps `drf_spectacular`, `apps.contracts` y `apps.alerts`.
  - Bloque `INTEGRATION_PLATFORM` con todas las variables de `tech-stack-decisions.md`.
  - `FIELD_ENCRYPTION_KEY`: obligatoria fuera de local; en local se deriva de `SECRET_KEY`.
  - `SPECTACULAR_SETTINGS`.
  - `CELERY_TASK_ROUTES` con las colas `ingest` y `callbacks`, y el beat (`requeue_stale_inbound` 60 s, `purge_integration_data` diario).
  - `.env.example` y `.env.local.example` con las variables nuevas (local: `CALLBACK_ALLOW_HOSTS=127.0.0.1,localhost`).
- [x] **Paso 3**: utilidades transversales nuevas:
  - `config/fields.py` (`EncryptedCharField` con MultiFernet).
  - `config/cache.py` (`cached`, `invalidate`, `etag_for`).
  - `config/metrics.py` (`incr`, `observe_latency`, `snapshot`).
  - `config/api_errors.py` (envelope v1 y excepciones con `code`).
  - `config/logging.py`: ampliar la máscara (`wst_*`, `sha256=`, `signing_secret`).
- [x] **Paso 4**: `accounts/permissions.py` (`IsSupervisor`, extraído de la permisión existente). `knowledge/views.py` lo reusa sin cambiar su comportamiento.

### B. Resiliencia (C-02, C-03)
- [x] **Paso 5**: `integrations/resilience.py`:
  - Añadir `full_jitter`, `Bulkhead` (P-RES-01), los hooks `on_breaker_open`/`on_breaker_close` (se disparan en las transiciones del `CircuitBreaker`) y `for_provider()` → tripleta.
  - `retry_reads` y `backoff_delay` pasan a usar full jitter, con la misma firma.
  - `openapi.py` y `knowledge/ai.py` aplican el bulkhead en el orden breaker → rate → bulkhead → HTTP.
- [x] **Paso 6**: `conversations/dispatch.py`:
  - `on_broker_down(hook)` y `on_broker_up(hook)`, invocados por `safe_delay`. El de "up" solo se llama si antes hubo una caída: bandera en memoria, O(1).
  - Parámetro `queue=` opcional.
  - `run_resilient` gana `countdown=` opcional con full jitter.
- [x] **Paso 7**: tests `tests/test_resilience_u1.py`: bulkhead (cupos, caducidad, liberación propia, falla rápida), hooks del breaker y del broker, y PBT de `full_jitter`. Los tests existentes de resiliencia siguen en verde.

### C. Alertas (C-06)
- [x] **Paso 8**: app `apps/alerts`:
  - `models.Alert` y su migración `0001`.
  - `services.raise_alert/ack/resolve/resolve_condition` (BR-AL-01..06).
  - `notify.broadcast` (WS `alert`) y la tarea `send_slack` (cola `callbacks`, bulkhead y breaker `slack`).
  - `apps.py` con `ready()`, que suscribe los hooks de breaker y broker.
  - El barrido `escalate_stuck_conversations` dispara y resuelve `conversations.stuck`.
- [x] **Paso 9**: `alerts/api_v1.py`: `GET /api/v1/alerts/` (cursor, filtro por estado y severidad) y `POST .../{id}/ack` y `.../{id}/resolve`, más el admin.
- [x] **Paso 10**: tests `tests/test_alerts.py`: deduplicación (PBT: N repeticiones → 1 con `count = N`), ventana de Slack, Slack apagado sin URL, auto-resolución, evento WS recibido por el consumer de agente, API con permisos y número de consultas.

### D. Integraciones: tokens, firma, ingesta y callbacks (C-04)
- [ ] **Paso 11**: `integrations/models.py`: `Integration` (`signing_secret` cifrado), `IntegrationToken` e `InboundRequest`, con la migración `0003` (aditiva, con índices y constraints). Admin sin mostrar hashes ni secretos.
- [ ] **Paso 12**: `integrations/tokens.py` (BR-TK), `signing.py` (BR-WH-06, nonce) y `auth.py` (`IntegrationTokenAuthentication`, `HasScope`, `IngestThrottle`).
- [ ] **Paso 13**: `integrations/ingest.py` (`parse_envelope`, `check_capacity` con histéresis y alerta, `accept` con carrera de idempotencia) y `handlers.py` (registro y handlers `conversation.open`, `note.create` y `alert.raise`; los de contratos se registran en el paso 17).
- [ ] **Paso 14**: `integrations/callbacks.py` (`assert_safe_url` con resolutor inyectable, transporte con IP fijada, `post_signed`). `integrations/tasks.py` gana:
  - `process_inbound` (`skip_locked` y `run_resilient`).
  - `deliver_callback`.
  - `requeue_stale_inbound`.
  - `purge_integration_data`.
  - `reprocess_inbound`.
  - Además, el comando `manage.py reprocess_inbound`.
- [ ] **Paso 15**: `conversations/services.py` gana un parámetro opcional, aditivo: `open_conversation(..., context=None)`. El `client_msg_id` de `post_customer_message` ya existe y no cambia.
- [ ] **Paso 16**: tests `tests/test_tokens.py`, `test_signing.py` (PBT de ida y vuelta y de mutación), `test_ingest.py` y `test_callbacks.py`:
  - Orden de errores 401/403/429/503/413/401-firma/400/422/409.
  - Idempotencia 202→200.
  - Sin I/O externo y como máximo 6 consultas.
  - Saturación con histéresis.
  - Broker caído → 202 + alerta + reencolado.
  - SSRF (privadas, loopback, IPv6-mapped, redirección, https) y reintentos de callback hasta `exhausted` con alerta.
  - Purga por lotes.
  - Ruta del webhook a la tarea en eager.

### E. Contratos (C-05)
- [ ] **Paso 17**: app `apps/contracts`:
  - `models.Contract` y `ContractValidation`, con su migración `0001`.
  - `schema.py` (`jsonschema`, `lru_cache`).
  - `validate_definition` (BR-CT-07, contra el spec OpenAPI).
  - `engine.ContractEngine` (lookups con presupuesto, todas las precondiciones, ejecución idempotente).
  - `services.validate/execute` (BR-EX-03 crea el caso y la `Correction`; BR-EX-04 ejecuta directo).
  - Hook al terminar una `Correction`, que actualiza la validación y el `InboundRequest` y dispara el callback (modifica `integrations/tasks.execute_correction` y `services.reject` con una llamada de una línea a un hook registrado).
  - Registro de los handlers `contract.validate` y `contract.execute`.
- [ ] **Paso 18**: migración de datos `contracts/0002_seed_contracts.py` (aditiva e idempotente) con `order.cancel` v1 y `order.change_slot` v1, más el admin con validación de la definición.
- [ ] **Paso 19**: tests `tests/test_contracts.py`:
  - Toda la tabla de ejemplos del FD con el mock (incluido X125 → solo `order.not_found`).
  - Entrada inválida sin llamar a Wuala.
  - Error y alerta.
  - Presupuesto → pending.
  - Ejecución con aprobación (caso + Correction + aprobar → callback) y sin aprobación (ejecución directa, idempotencia y nunca reejecutar `running`).
  - Definición inválida rechazada.

### F. API v1 y documentación OpenAPI
- [ ] **Paso 20**: `integrations/api_v1.py`:
  - CRUD de integraciones.
  - Emitir, revocar y rotar tokens (supervisor).
  - `POST /hooks/inbound/` y `GET /hooks/requests/{id}/`.
  - `GET /ops/metrics`.
- [ ] **Paso 21**: `contracts/api_v1.py`: catálogo con `cached` y ETag, detalle, CRUD para supervisores y `POST /{key}/validate|execute`. Doble autenticación (JWT de agente o token con scope).
- [ ] **Paso 22**: `config/urls_v1.py` montado en `/api/v1/`, más `/api/schema/` y `/api/docs/` (staff fuera de local). Exception handler v1 con el envelope `{"error":{...}}` solo bajo `/api/v1/`; la API actual conserva su formato (P10).
- [ ] **Paso 23**: tests `tests/test_api_v1.py`: permisos (agente, supervisor, token y scopes), paginación por cursor, envelope de errores, ETag/304, consultas por listado y `/api/schema/` sin errores de generación.

### G. Calidad, gate y smoke
- [ ] **Paso 24**: `scripts/coverage_gate.py`, con umbrales por archivo (NFR-M5) y el target `make cov-gate`.
- [ ] **Paso 25**: `infra/ci/architecture-gate.sh`:
  - AGATE-15: imports entre apps solo por `services`, `models`, `realtime`, `dispatch`, `resilience`, `openapi`, `rules`, `handlers` o `permissions`.
  - AGATE-16: `ingest.py` y la vista de ingesta sin `httpx` ni `OpenAPIClient`.
  - AGATE-17: toda `@shared_task` nueva tiene ruta de cola en `CELERY_TASK_ROUTES`.
  - AGATE-04/INT-OUT incluyen `callbacks.py` y `notify.py` (`timeout=` explícito).
- [ ] **Paso 26**: `scripts/smoke_e2e.py` (escenarios añadidos; los 7 actuales intactos):
  - (8) crear integración y token por la API de supervisor;
  - (9) webhook firmado `contract.validate` (A1235) → GET `done/valid`;
  - (10) el mismo webhook repetido → 200 con el mismo id; replay de la firma → 401;
  - (11) `contract.execute` `order.cancel` → caso en cola con Correction → aprobar por WS → GET `done/executed`, con callback recibido por un servidor HTTP local;
  - (12) `alert.raise` → evento `alert` en el WS de agente;
  - (13) latencia: 200 webhooks, p95 < 50 ms (NFR-R1).
- [ ] **Paso 27**: `.gitlab-ci.yml`: `cov-gate` en el job de tests del backend. `docker-compose.yml`: el worker escucha `-Q default,ingest,callbacks`.

### H. Documentación y cierre
- [ ] **Paso 28**: README (sección "Plataforma de integración": tokens, webhook, firma con ejemplos en curl y Python, contratos y alertas) y `CLAUDE.md` (CTX-02: apps nuevas, comandos y número de tests).
- [ ] **Paso 29**: `bfi-docs/construction/u1-plataforma-integracion/code/code-summary.md`, con archivos creados y modificados, tests, cumplimiento por regla (resumen compliant/non-compliant/N/A) y desviaciones.
- [ ] **Paso 30**: verificación local completa: pytest, cobertura por archivo, ruff y ruff format, `manage.py check` y `check --deploy` (con env de producción simulado), `makemigrations --check`, AGATE, Vitest y build (sin regresión) y smoke completo.
  - **Añadido (2026-12-17, Docker disponible)**: pytest también contra **Postgres 16 + Redis 7 reales** en contenedores (`TEST_DATABASE_URL`, `REDIS_URL`) y `docker compose build`. Complementa SQLite (no lo reemplaza) y reduce el CONSEQ de A1-D10 y NFR-D1.

## Trazabilidad
| Requisito | Pasos |
|---|---|
| FR-01 | 11, 12, 16, 20, 23 |
| FR-02 | 13, 14, 16, 20, 26 |
| FR-03 | 17, 18, 19, 21, 26 |
| FR-04 | 14, 16, 26 |
| FR-05 | 5, 6, 7 |
| FR-06 | 8, 9, 10, 26 |
| SEC-A1-01/02/03/06/07 | 3, 4, 11, 12, 13, 14, 16, 20 |
| NFR-R1/R2/R3 | 13, 16, 26 |
| NFR-M5/M6 | 7, 10, 16, 19, 24 |
| NFR-O1..O3 | 3, 14, 20 |

## Alcance estimado
30 pasos, unos 35 archivos nuevos o modificados en el backend y unos 150 tests nuevos. Sin cambios de frontend en U1, salvo verificar que no hay regresión.
