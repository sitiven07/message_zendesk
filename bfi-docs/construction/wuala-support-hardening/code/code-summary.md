# Resumen de código — wuala-support-hardening

**Unidad**: endurecimiento brownfield de `wuala-support/` · **Plan**: 34/34 pasos · **Respaldo**: `liquidador/wuala-support.bak-20261216/`

## Verificación (G2)
| Chequeo | Resultado |
|---|---|
| AGATE (`infra/ci/architecture-gate.sh`) | ✅ 14 bloqueantes verdes · 2 de revisión con objetivo · 0,4 s |
| ruff check + format | ✅ 69 archivos |
| `makemigrations --check` | ✅ sin cambios pendientes |
| pytest | ✅ 93 passed (19 originales intactos + 74 nuevos) · cobertura de líneas 85 % |
| Vitest | ✅ 57 passed · 100 % de líneas, ramas y funciones en `messages.ts`, `socket.ts`, `store.ts` y `api.ts` |
| eslint / prettier / tsc | ✅ |
| Smoke E2E real (uvicorn + HTTP/WS) | ✅ 7/7 escenarios |
| `check --deploy` con perfil de producción | ✅ 0 avisos (test en subproceso) |

## Cambios por bloque
**Tooling**
- `requirements.in` y `requirements-dev.in` con locks **universales con hashes** (uv, `fork-strategy fewest`, solo CPython en linux/win32/darwin vía `[tool.uv]`).
- `pyproject.toml` (ruff, pytest, coverage) y ruff aplicado al backend.
- `__str__` en Message, ConversationEvent y Correction.

**Seguridad y configuración**
- `settings.py`:
  - `DJANGO_ENV` local/production; seguro por defecto: `SECRET_KEY` ≥ 50 caracteres y hosts sin `*`.
  - En producción: SSL, HSTS, cookies seguras y CSP.
  - MFA TOTP en el admin, throttles de login, handler de excepciones, logging JSON y límite de subida de 1 MB.
- Archivos nuevos en `config/`:
  - `logging.py`: `request_id` y redacción de datos sensibles.
  - `middleware.py`: X-Request-ID, CSP y cabeceras.
  - `exceptions.py`, `health.py` (readiness 200/503) y `celery.py` (propagación del `request_id`).
- `accounts/throttles.py` y vista de login con throttle y log `security`.
- `consumers.py`:
  - Límite de 64 KB por frame.
  - Validación de enteros, `client_msg_id` y `value`.
  - Cierre 4401 con log de seguridad.
- `seed_support --demo` bloqueado con `DJANGO_ENV=production`.

**Resiliencia**
- `integrations/resilience.py`: RateLimiter, CircuitBreaker con prueba única en half-open, `retry_reads` y `backoff_delay`.
- `openapi.py`:
  - Funciona como context manager.
  - Clasifica 429/5xx y errores de red como transitorios.
  - Reintenta solo los GET y envía `Idempotency-Key` en las escrituras.
- `knowledge/ai.py`: timeout, rate limit `AI_RATE`, circuit breaker y 1 reintento. Si falla, responde con el artículo.
- `Correction.idempotency_key` con la migración aditiva `0002`.
- `conversations/dispatch.py`: `safe_delay` (broker caído → escala), `escalate_stuck` (guardia de `seq`/`updated_at`) y `run_resilient` (2 reintentos → escala).
- Tareas:
  - IA y operación con reintento y luego escalamiento.
  - Correcciones idempotentes (una `running` huérfana pasa a `failed` y escala, sin reescritura).
  - Barrido `escalate_stuck_conversations` (beat cada 30 s, umbral de 60 s).
- La aprobación con el broker caído devuelve la corrección a `proposed`, con nota interna.

**Validación**
- REST: `limit` 1–200, `before` ≥ 1 y `status` válido, o 400.
- `q` acotado a 100 caracteres y protegido contra desbordes de pk.
- CSAT con parseo seguro.
- `integrations/schemas.py` con `clean()` en CorrectionRule/Topic y `FullCleanMixin` en los serializers.

**Frontend**
- Configuración raíz: Vitest con umbrales de cobertura, ESLint 9 flat, Prettier.
- Tests:
  - SDK: ejemplos, fast-check y un FakeWebSocket para reconexión, 4401, heartbeat y outbox.
  - Store: todas las ramas.
  - api: MSW con 200/400/401+refresh/500/payload corrupto.
- nginx: CSP, nosniff, Referrer y Permissions-Policy, caché de activos.
- Docker y compose con tags fijos; `pip install --require-hashes`.

**Operación**
- `.env.local.example`, `scripts/dev.sh` y `scripts/dev.ps1`.
- Makefile con los targets dev-setup, dev, test, lint, smoke, gate y lock.
- `scripts/smoke_e2e.py`.
- `.gitlab-ci.yml`: lint+gate → test (SQLite, Postgres, frontend, smoke) → build → security (pip-audit, npm audit, SBOM).
- `.gitignore` ampliado; `dump.rdb` eliminado (hay copia en el respaldo).
- README: local sin Docker, resiliencia, calidad, producción y checklist de infraestructura.

## Desviaciones y refinamientos (para revisión)
1. **BR-32**: el bloqueo de la semilla demo usa `DJANGO_ENV=production` en vez de `DEBUG=False`. Así, el compose demo (`DJANGO_ENV=local`, `DEBUG=0`) sigue funcionando.
2. **Lock**: se usa `uv pip compile --universal` en vez de `pip-compile`. El lock de pip-tools compilado en Windows omitía `uvloop`, y `--require-hashes` habría fallado en la imagen Linux.
3. **Bug previo corregido** en el SDK: `(import.meta as any).env` no lo reemplaza Vite, así que `VITE_API_URL`/`VITE_WS_URL` no tenían efecto en los builds. Ahora se usa `import.meta.env.X` tipado (`env.d.ts`).
4. **Extra de INT-OUT-01/02**: el cliente del LLM no tenía rate limit ni reintentos; los añadió el gate. Hay nuevas variables `AI_RATE` y `AI_RETRIES`.
5. **HSTS preload**: queda opcional (`DJANGO_HSTS_PRELOAD`) y W021 se silencia solo cuando está apagado (el preload es casi irreversible).
6. `wsUrl()` acepta un parámetro opcional `loc` (cambio aditivo, compatible).
7. Fuera del alcance de las reglas de AGATE, el texto libre «quiero hablar con un asesor» en el menú principal no escala; el bot reconoce el botón `nav:human` y "asesor". Se conservó el comportamiento por RNF-05.

## Cumplimiento de extensiones
| Extensión | Estado |
|---|---|
| Security Baseline | ✅ aplicables cumplidas. N/A con checklist en el README: 01/02/06/07 y la parte de infraestructura de 14 |
| Django REST (Sec, Async, Model) | ✅ AGATE verde |
| Async Integration C (AIN-RES) | ✅ RES-02 bloqueante. Revisión: RES-01 (idempotencia por `seq`/clave) y RES-03 (estado terminal = escalamiento persistido) |
| Integrations B (INT-OUT) | ✅ 01/02/03 en Wuala y LLM |
| Frontend C (FE-QA) | ✅ FE-QA-06 adaptado (100 % de ramas). FE-QA-03 reemplazado por el smoke WS; FE-QA-04 N/A |
| PBT parcial | ✅ Hypothesis (render, lookup, condiciones, esquema, normalize, menú, backoff) y fast-check (merge/lastMessageId), con semillas fijas |

## Limitaciones conocidas
- Los estáticos del admin en producción requieren `collectstatic` + nginx/CDN; en local los sirve Django con `DEBUG`.
- Los tests de `api.ts` imprimen en stderr el aviso de jsdom «navigation not implemented» (por `location.reload`); no afecta el resultado.
- El Postgres real y RabbitMQ/Redis no se probaron localmente (P1: sin Docker). Los cubre el job `test:backend-postgres` en CI.
