# Ejecución de pruebas unitarias

## Backend (pytest · SQLite en memoria · `config.settings_test`)
```sh
cd backend
.venv/Scripts/python -m pytest -q                # Windows (Linux: .venv/bin/python)
.venv/Scripts/python -m coverage run -m pytest -q && .venv/Scripts/python -m coverage report
```
Resultado: **93 tests colectados (0 errores de colección), 93 pasan**, cobertura de líneas 85 %.

| Archivo | Qué cubre |
|---|---|
| `test_flow.py`, `test_rules.py`, `test_websocket.py` | 19 tests originales (sin modificar las aserciones) |
| `test_resilience.py` | rate limiter, circuit breaker, reintentos solo en GET, `Retry-After`, `Idempotency-Key`, timeouts, proveedor de IA |
| `test_tasks_resilience.py` | IA/operación → reintento → escalamiento, redelivery sin doble escritura, corrección huérfana, barrido de 60 s, broker caído |
| `test_validation.py` | REST 400, WS inválido, CSAT, esquema de reglas, readiness, cabeceras, X-Request-ID, throttle de login, `check --deploy` de producción, semilla demo bloqueada |
| `test_properties.py` | Hypothesis (perfil `ci` determinista) |

## Frontend (Vitest · jsdom · MSW)
```sh
npm test                       # o: npm run test:coverage
```
Resultado: **57 tests, 5 archivos**. Cobertura del 100 % en líneas, ramas y funciones de `messages.ts`, `socket.ts`, `store.ts` y `api.ts`. El umbral del 100 % de ramas en `messages.ts` y `store.ts` hace fallar el comando si baja.

Nota: `api.test.ts` imprime en stderr «Not implemented: navigation» de jsdom (por `location.reload` en el logout). Es esperado y no es un fallo.

## Si un test falla
Correr solo ese archivo (`pytest tests/test_x.py -x -q` / `npx vitest run ruta`), corregir y volver a correr la suite completa + `sh infra/ci/architecture-gate.sh`.
