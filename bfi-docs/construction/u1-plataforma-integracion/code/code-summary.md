# Resumen de código: U1 Plataforma de integración (amendment-1)

- **Unidad**: U1, brownfield sobre `wuala-support/`.
- **Plan**: 30/30 pasos (`construction/plans/u1-plataforma-integracion-code-generation-plan.md`).
- **Requisitos cubiertos**: FR-01..06, SEC-A1-01/02/03/06/07, NFR-R1..R3, NFR-M5/M6 y NFR-O1..O3.
- **Respaldo previo al hardening**: `liquidador/wuala-support.bak-20261216/`. No se tocó.

## Verificación (G2)
| Chequeo | Resultado |
|---|---|
| AGATE (`infra/ci/architecture-gate.sh`) | ✅ 17 bloqueantes verdes, 2 de revisión con objetivo, 1,7 s (salida literal en `audit.md`) |
| pytest (SQLite) | ✅ 335 passed (93 previos intactos + 242 nuevos). Cobertura global de líneas y ramas: 91 % |
| pytest contra **Postgres 16 + Redis 7 reales** (Docker) | ✅ 335 passed con `TEST_DATABASE_URL` y `TEST_REDIS_URL` (nuevo) |
| Gate de cobertura por archivo (NFR-M5, `scripts/coverage_gate.py`) | ✅ 26 archivos críticos. Los archivos de ≥ 95 % (`tokens`, `signing`, `auth`, `callbacks`) están entre 96 y 100 %; el conjunto crítico, en 98 % |
| ruff check + format | ✅ 119 archivos |
| `manage.py check` / `makemigrations --check` | ✅ sin problemas ni migraciones pendientes |
| `check --deploy` con perfil de producción | ✅ 0 avisos (test en subproceso, ahora con `FIELD_ENCRYPTION_KEY`) |
| OpenAPI (`spectacular --validate --fail-on-warn`) | ✅ 0 avisos y solo rutas `/api/v1/` |
| Vitest / eslint / prettier / tsc / build | ✅ 57 passed, sin regresión de frontend (U1 no cambia el frontend) |
| Smoke E2E real (uvicorn + HTTP/WS) | ✅ 13/13 (7 previos + 6 nuevos) |
| `docker compose build` | ✅ 6 imágenes (backend, worker, beat, migrate, widget, agent-desk) |

**Smoke nuevo**:
- (8) integración y token por la API de supervisor;
- (9) `contract.validate` firmado → `done/valid`;
- (10) duplicado → 200 con el mismo id; replay de la firma → 401 `replayed`;
- (11) `contract.execute order.cancel` → caso con Correction → aprobación por WS → `done/executed`, con callback firmado recibido y verificado en un servidor HTTP local;
- (12) `alert.raise` → evento WS `alert`;
- (13) 200 webhooks: **aceptación p95 ≤ 20 ms** en el servidor (NFR-R1 < 50 ms). En el cliente, con procesamiento eager en línea: p50 48 ms, p95 67 ms.

## Archivos (backend salvo indicación)
**Creados (54)**

| Área | Archivos |
|---|---|
| Configuración | `config/api_errors.py`, `cache.py`, `fields.py`, `metrics.py`, `openapi.py`, `pagination.py`, `urls_v1.py` |
| Cuentas | `apps/accounts/permissions.py` |
| Alertas | `apps/alerts/*`: `models`, `services`, `notify`, `hooks`, `tasks`, `api_v1`, `admin`, `apps`, `migrations/0001` |
| Contratos | `apps/contracts/*`: `models`, `schema`, `engine`, `services`, `handlers`, `tasks`, `api_v1`, `admin`, `apps`, `migrations/0001`, `0002_seed_contracts` |
| Integraciones | `tokens.py`, `signing.py`, `auth.py`, `ingest.py`, `handlers.py`, `inbox.py`, `callbacks.py`, `api_v1.py`, `migrations/0003_integration_platform.py` y el comando `reprocess_inbound` |
| Tests | `test_tokens`, `test_signing`, `test_ingest`, `test_callbacks`, `test_contracts`, `test_api_v1`, `test_alerts`, `test_resilience_u1`, `test_config_utils` |
| Raíz del proyecto | `scripts/coverage_gate.py` |

**Modificados (29), todos aditivos**

| Área | Archivos |
|---|---|
| Configuración | `config/settings.py`, `settings_test.py`, `logging.py`, `exceptions.py`, `urls.py` |
| Conversaciones | `apps/conversations/services.py`, `dispatch.py`, `tasks.py` |
| Integraciones | `apps/integrations/models.py`, `admin.py`, `openapi.py`, `resilience.py`, `services.py`, `tasks.py` |
| Conocimiento | `apps/knowledge/ai.py`, `views.py` |
| Dependencias | `requirements.in` y los locks |
| Tests | `tests/test_validation.py` |
| Raíz del proyecto | `.env.example`, `.env.local.example`, `.gitlab-ci.yml`, `Makefile`, `README.md`, `docker-compose.yml`, `infra/ci/architecture-gate.sh`, `scripts/smoke_e2e.py`, `CLAUDE.md` |

**Compatibilidad (P10)**:
- Protocolo WS: solo se añadió el evento `alert` para agentes.
- API legada y textos del bot: sin cambios.
- Migraciones: solo aditivas.
- `open_conversation`, `OpenAPIClient.call` y `safe_delay`: ganaron parámetros opcionales.

## Cumplimiento por regla
| Extensión / regla | Estado | Evidencia |
|---|---|---|
| **Security Baseline** | | |
| SECURITY-03 (logs sin secretos) | ✅ compliant | `redact()` enmascara `wst_…` y `sha256=…`. PBT: `mask()` nunca contiene el secreto |
| SECURITY-05 (validación de entrada) | ✅ compliant | sobre tolerante con validadores por tipo, JSON Schema compilado y `Idempotency-Key` con regex |
| SECURITY-08 (authn/authz) | ✅ compliant | token por hash + `compare_digest`, scopes por vista y por tipo, supervisores para gestionar, 404 entre integraciones |
| SECURITY-09/15 (errores sin filtrar) | ✅ compliant | envelope v1. Token inválido → 401 único sin motivo (el motivo va solo al log) |
| SECURITY-10 (cripto) | ✅ compliant | HMAC-SHA256 + ventana ±300 s + nonce. Secretos de firma cifrados con Fernet (MultiFernet para rotar) |
| SECURITY-11 (rate limit) | ✅ compliant | 120/min por token → 429 + `Retry-After` |
| SECURITY-12 (secretos) | ✅ compliant | sin literales. `FIELD_ENCRYPTION_KEY` obligatoria fuera de local; el token y el secreto se muestran una sola vez |
| SECURITY-13 (SSRF) | ✅ compliant | `callbacks.assert_safe_url`: todas las IP públicas, IPv4-mapped, IP fijada sin segunda resolución, sin redirecciones |
| SECURITY-01/02/06/07/14 infra | N/A | checklist de infraestructura del README (sin cambios en U1) |
| **Django REST** | | |
| Api (solo `/api/v1`) | ✅ compliant | cursor, envelope, OpenAPI limitado a v1 por un hook de preprocesado |
| Sec (DJ-SEC-01/02/03/04/07) | ✅ compliant | AGATE |
| Async (DJ-ASYNC-02/04/05) | ✅ compliant | AGATE. Tareas con `run_resilient` y `retry_on` acotado |
| Model (DJ-MODEL-02) | ✅ compliant | AGATE. Constraints únicos y condicionales e índices en las migraciones |
| **Async Integration** | | |
| A/B (encolado y colas) | ✅ compliant | `safe_delay(queue=…)`, colas `ingest` y `callbacks`, AGATE-17 y worker `-Q …,ingest,callbacks` |
| C (AIN-RES-01/02/03) | ✅ compliant | inbox `skip_locked` con efecto una sola vez; ejecución `running` nunca repetida; estados terminales `failed`/`exhausted` con alerta |
| D (backpressure) | ✅ compliant | `ingest.shedding` con 503 e histéresis del 80 %; bulkheads por proveedor y por integración |
| **Integrations** | | |
| A INT-WHK (firma, replay, idempotencia, tolerancia) | ✅ compliant | `test_signing` (PBT) y `test_ingest` (orden de errores completo) |
| B INT-OUT-01/02/03 | ✅ compliant | AGATE con `callbacks.py` y `notify.py`: bulkhead, jitter por tarea y `timeout=` explícito |
| C (contratos y documentación) | ✅ compliant | OpenAPI validado, ejemplos curl/Python en el README y contratos versionados contra el spec |
| **Frontend B, C** | N/A en U1 | sin cambios de frontend; FE-QA-06 sigue verde (AGATE) |
| **PBT parcial** | | |
| PBT-02 (ida y vuelta) | ✅ compliant | `sign`/`verify` y `parse` del token |
| PBT-03 (invariantes) | ✅ compliant | `full_jitter` dentro de `[0, min(cap, base·2^n)]`; dedupe N → 1 alerta con count N |
| PBT-07/08/09 | ✅ compliant | mutación de un byte → firma inválida; `mask()`/`redact()`; semillas de Hypothesis por defecto |
| **Mandatos** | | |
| CONSEQ | ✅ | ver la sección siguiente |
| BT-SMOKE | ⏳ | corresponde a la puerta de Build & Test de U1 |

## CONSEQ vigentes en esta puerta
- **NFR-R1 / A1-D11**: el p95 de aceptación (≤ 20 ms) se midió en local, en secuencia y con SQLite. No podrás afirmarlo bajo concurrencia real sin una prueba de carga contra Postgres + Redis + broker.
- **NFR-D1 / A1-D10**: este CONSEQ quedó reducido.
  - Las pruebas corren contra Postgres 16 y Redis 7 reales (Docker): `select_for_update(skip_locked)`, constraints condicionales y `cache.add`/`incr` atómicos.
  - Lo que sigue sin probar es un despliegue con varios workers y RabbitMQ. No podrás garantizar los límites globales del bulkhead sin la caché Redis compartida (en producción ya está en compose).
- **NFR-S16**: sin una `FIELD_ENCRYPTION_KEY` estable no podrás descifrar los `signing_secret` existentes. Para rotarla, se antepone la clave nueva (MultiFernet) y se conserva la anterior.
- **Métricas operativas** (NFR-O5): viven en caché, cubren la última hora y se pierden al reiniciar Redis. No podrás conectar Grafana sin Prometheus u OpenTelemetry (fuera de alcance).
- **Callbacks en local**: `CALLBACK_ALLOW_HOSTS` solo se respeta con `DJANGO_ENV=local`. No podrás recibir callbacks en `127.0.0.1` en producción (por diseño, SSRF).

## Desviaciones y refinamientos (para revisión)
1. **Rate de Wuala**: se mantiene en 10/s, el valor real del sistema. El documento NFR decía 20/s como "el actual", y eso era un error del documento.
2. **`InboundRequest`** gana `token_prefix` (no repudio) y `awaiting_approval` (excluye de la saturación los pedidos que esperan aprobación, BR-EX-03).
3. **Rotación de token**: el token nuevo hereda la misma vigencia que tenía el anterior (`expires_at − created_at`), con tope de 365 días, y el anterior conserva 24 h de gracia.
4. **`open_conversation`** gana `start_bot=False` además de `context`. Es necesario para BR-CO-01 (el caso de integración no pasa por el bot). El cambio es aditivo.
5. **BR-WH-02**: el scope `hooks:write` se valida en el paso 2. El scope por tipo (`contracts:*`) se valida al conocer el `type` (después del sobre), porque viene en el cuerpo.
6. **`ContractValidation`** amplía sus estados:
   - estado `pending`, por el presupuesto;
   - ejecuciones `running` (guarda contra la doble escritura) y `rejected`;
   - campos `execution_result`, `created_by` y `purged_at`.
7. **Ejecución directa sin caso**: no crea `Correction`, porque su `conversation` es obligatoria. La guarda de "no repetir" es `execution = running` en la validación. Si viene `conversation_id`, se deja una nota interna.
8. **Wuala caído al validar por webhook**: el pedido termina `done`, con `result.status = error` y `error_code = wuala_unavailable`, más la alerta `contract.error`. No se reintenta a nivel de pedido, porque `retry_reads` ya reintentó las lecturas y así se evitan validaciones duplicadas.
9. **Alerta nueva `inbound.upstream_unavailable`** (warning): BR-PR-02 pide "alerta" sin nombrarla. Se dispara cuando un pedido agota sus reintentos transitorios.
10. **`requeue_stale_inbound`** también reencola los pedidos `processing` huérfanos con más de 5 min (caso límite del modelo lógico).
11. **Latencia**: la métrica `ingest` mide solo la aceptación y el encolado se agenda después (`ingest.schedule`). En producción el procesamiento lo hace el worker; en el smoke (eager) corre en línea y por eso se informa aparte.
12. **AGATE-15**: además de las fachadas del plan, se admiten:
    - `schemas`, `auth` y `engine`;
    - `tasks`, solo para obtener el objeto tarea que encola `safe_delay` (uso previo del bot);
    - `ws_auth`, la fachada de autenticación WS que ya existía.
13. **API extra**: `POST /api/v1/integrations/{id}/signing-secret` rota el secreto de firma. El secreto se muestra una sola vez, igual que el token.
14. **Retención**: la purga de `ContractValidation` va en una tarea propia, `contracts.purge_contract_data` (diaria). La dependencia va contratos → integraciones, nunca al revés. Nunca purga validaciones `pending_approval` ni `running`.
15. **Gate de cobertura**: usa el porcentaje combinado de líneas y ramas de coverage.py por archivo.

## Limitaciones conocidas
- La consola (U3) aún no consume esta API. Integraciones, tokens, contratos y alertas se gestionan hoy por la API v1, Swagger (`/api/docs/`) y el admin.
- Omnicanal (WhatsApp/Facebook) e iframe instalable quedan en U2. El esquema estrella, la caché de lectura y los diagramas, en U4.
