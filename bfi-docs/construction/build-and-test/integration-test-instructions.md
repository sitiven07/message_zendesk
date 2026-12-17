# Pruebas de integración

## Alcance
Integraciones validadas **en proceso** (sin servicios externos): Django ↔ Channels (InMemory) ↔ Celery (eager) ↔ cliente OpenAPI ↔ API Wuala simulada (`mock_transport.py`, mismo camino de código que el modo live).

| Escenario | Prueba |
|---|---|
| WS cliente ↔ WS agente (asignación, mensajes, nota interna) | `tests/test_websocket.py` |
| Bot → Celery → OpenAPI → reglas → corrección | `tests/test_flow.py`, `tests/test_tasks_resilience.py` |
| Aprobación desde el panel → `execute_correction` | `test_flow.py::test_cancel_with_wualer_management_requires_approval` |

## Postgres real (bloqueos `SELECT … FOR UPDATE SKIP LOCKED`)
```sh
TEST_DATABASE_URL=postgres://usuario:clave@host:5432/wuala_test python -m pytest -q
```
**No ejecutado localmente** (P1: sin Docker). Cubierto por el job `test:backend-postgres` de `.gitlab-ci.yml` (servicio `postgres:16.6-alpine`).

## Redis + RabbitMQ reales
Se ejercitan con `docker compose up --build` (demo). No forman parte de la validación local acordada; el código de resiliencia (broker caído → escala) está probado con fallos simulados.
