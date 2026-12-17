# Resumen de construcción y pruebas: U1 Plataforma de integración (amendment-1)

## Estado de la construcción
- **Herramientas**: pip con `--require-hashes` (backend), Vite 5 + tsc (SPA) y Docker Compose v5.8.1.
- **Estado**: ✅ Éxito.
- **Artefactos**: 6 imágenes de compose, `apps/widget/dist` (151 kB) y `apps/agent-desk/dist` (165 kB).
- **Tiempo**: `docker compose up -d --build` ~2 min con caché; suite backend ~77 s (SQLite) y ~3,7 min (Postgres + Redis).

## Ejecución de pruebas
| Suite | Total | Pasan | Fallan | Cobertura | Estado |
|---|---|---|---|---|---|
| Backend pytest, SQLite (0 errores de colección) | 336 | 336 | 0 | 91 % (líneas + ramas) | ✅ |
| Backend pytest, **Postgres 16 + Redis 7 reales** | 336 | 336 | 0 | — | ✅ |
| Gate de cobertura por archivo (NFR-M5) | 26 archivos | 26 | 0 | críticos: 98 % | ✅ |
| Frontend Vitest | 57 | 57 | 0 | 100 % de ramas (SDK, store, api) | ✅ |
| Integración con worker real + RabbitMQ (colas `ingest`/`callbacks`) | 4 | 4 | 0 | — | ✅ |
| Smoke E2E funcional (`smoke_e2e.py`) | 13 | 13 | 0 | — | ✅ |
| **BT-SMOKE-01**: stack de compose (`bt_smoke.py`) | 21 | 21 | 0 | — | ✅ |
| **BT-SMOKE-01**: modo dev (`dev.ps1 run`) | 20 + estáticos del admin | 21 | 0 | — | ✅ |
| Rendimiento NFR-R1 (200 webhooks) | aceptación p95 ≤ 20 ms (meta < 50 ms) | ✅ | — | — | ✅ (sin carga concurrente, ver CONSEQ) |
| Contrato (OpenAPI v1) | `spectacular --validate --fail-on-warn` | ✅ | 0 avisos | — | ✅ |
| Seguridad | pip-audit (lock de producción), npm audit de producción | ✅ | 0 | — | ✅ |
| Linters, tipos y AGATE | ruff (118 archivos), eslint, prettier, tsc, AGATE (17 bloqueantes) | ✅ | 0 | — | ✅ |

## Defectos encontrados y corregidos en esta etapa
1. **Comentario en línea tomado como valor en Docker** (previo al amendment; lo detectó el BT-SMOKE con el worker real).
   - `.env.example` tenía `WUALA_OPENAPI_SPEC=   # …`, y Compose le asignaba el valor `# ruta o URL…`. Toda carga del spec de Wuala fallaba en el stack Docker: el bot, las correcciones y los contratos.
   - Lo mismo pasaba con `SLACK_ALERT_WEBHOOK_URL`, que añadí en U1.
   - SQLite y el modo eager no lo mostraban.
   - Corrección: los comentarios de las variables vacías van en su propia línea. El test de regresión `test_env_examples_have_no_inline_comment_on_empty_values` lo protege.
2. **BT-SMOKE en modo dev**: el check exigía un bundle en `/assets` y Vite dev sirve `/src/main.tsx`. Era un defecto del script de smoke, no del producto: ahora verifica el módulo de entrada.

## Cumplimiento por regla (extensiones activas)
| Extensión | Estado |
|---|---|
| Security Baseline | ✅ compliant: 03, 05, 08, 09/15, 10, 11, 12, 13 (evidencia en `security-test-instructions.md`). N/A: 01/02/06/07/14 de infraestructura (checklist del README) |
| Django REST: Api (/api/v1), Sec, Async, Model | ✅ compliant (AGATE: DJ-SEC-01/02/03/04/07, DJ-ASYNC-02/04/05, DJ-MODEL-02; OpenAPI v1 sin avisos) |
| Async Integration A, B, C, D | ✅ compliant: colas reales `ingest`/`callbacks` probadas con el worker; AIN-RES-01/02/03; shedding 503 con histéresis |
| Integrations A (INT-WHK), B (INT-OUT), C | ✅ compliant: firma, replay e idempotencia por HTTP real; INT-OUT-01/02/03 en `callbacks.py` y `notify.py`; SSRF con el worker real |
| Frontend B, C | ✅ compliant: FE-QA-06 verde, SPA con CSP de nginx verificada por HTTP, sin regresión (57 tests) |
| PBT parcial (02, 03, 07, 08, 09) | ✅ compliant (Hypothesis) |
| **BT-SMOKE** | ✅ todas las URLs públicas y anunciadas (compose: 5173, 5174, 8000/admin y 15672; dev: 5173, 5174 y 8000/admin) con status y contenido |
| **CONSEQ** | ✅ ver la sección siguiente |

## CONSEQ vigentes
- **A1-D11**: no podrás afirmar el p95 bajo concurrencia real sin una prueba de carga con varios workers.
- **NFR-D1 / A1-D10**: quedó reducido, porque ya se probaron Postgres, Redis y RabbitMQ reales con un worker. No podrás garantizar los límites globales del bulkhead con varias réplicas sin Redis compartido (el compose ya lo usa).
- **NFR-S16**: sin una `FIELD_ENCRYPTION_KEY` estable no podrás descifrar los secretos de firma guardados.

## Estado general
- **Construcción**: ✅ Éxito.
- **Todas las pruebas**: ✅ Pasan.
- **Listo para la siguiente unidad**: Sí. U1 queda cerrada; sigue U2 (omnicanal + iframe instalable).
