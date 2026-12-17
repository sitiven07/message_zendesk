# Resumen de construcción y pruebas — wuala-support

## Estado de la construcción
- **Herramientas**: Vite 5 + tsc (SPA), pip con `--require-hashes` (backend)
- **Estado**: ✅ Éxito
- **Artefactos**: `apps/widget/dist`, `apps/agent-desk/dist`, `backend/.venv` local; SBOM backend
- **Tiempo**: build SPA ~24 s · setup local desde cero 276 s

## Ejecución de pruebas
| Suite | Total | Pasan | Fallan | Cobertura | Estado |
|---|---|---|---|---|---|
| Backend pytest (0 errores de colección) | 93 | 93 | 0 | 85 % líneas | ✅ |
| Frontend Vitest | 57 | 57 | 0 | 100 % ramas (SDK, store, api) | ✅ |
| Integración en proceso (WS, Celery, OpenAPI mock) | incluida arriba | — | 0 | — | ✅ |
| Smoke E2E funcional (RF-07) | 7 | 7 | 0 | — | ✅ |
| Smoke HTTP/WS de URLs (BT-SMOKE-01) | 12 | 12 | 0 | — | ✅ |
| `dev.ps1 run` (modo dev) | 6 URLs | 6 | 0 | — | ✅ |
| Rendimiento | N/A | — | — | — | N/A (sin requisito de carga en el alcance) |
| Contrato | N/A | — | — | — | N/A (API sin consumidores externos nuevos; compatibilidad cubierta por los tests originales) |
| Seguridad | pip-audit ×2, npm audit prod, SBOM | ✅ | 0 en producción | — | ✅ · ⚠️ 10 vulnerabilidades solo de desarrollo (pendiente de decisión) |
| Linters / tipos / AGATE | ruff, eslint, prettier, tsc, gate | ✅ | 0 | — | ✅ |

## Defectos encontrados y corregidos en esta etapa
1. **Proxy de desarrollo roto en Node ≥ 17** (previo): Vite apuntaba a `localhost:8000`, que Node resuelve a `::1` mientras uvicorn escucha en IPv4. Por eso `/api` y `/ws` daban 500 en modo local sin Docker. Corregido a `127.0.0.1` en ambos `vite.config.ts`.
2. **Gate en Windows**: `python3` resolvía al atajo de Microsoft Store. Ahora el gate prueba la ejecución y cae a `python`.
3. Verificado en un build real: `VITE_API_URL`/`VITE_WS_URL` ahora sí quedan en el bundle (corrección de Code Generation).

## Estado general
- **Construcción**: ✅ Éxito
- **Todas las pruebas**: ✅ Pasan
- **Listo para Operations**: Sí. Queda pendiente decidir la actualización de las herramientas de desarrollo (Node 22 + Vite/Vitest).

## No verificado localmente (por P1, sin Docker)
Postgres, Redis y RabbitMQ reales, construcción de imágenes Docker y cabeceras de nginx. Cubiertos por los jobs de `.gitlab-ci.yml` y el checklist del README.
