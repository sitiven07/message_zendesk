# Pruebas de integración: U1

## 1. Postgres 16 + Redis 7 reales (complementan SQLite + LocMem)
```sh
docker run -d --rm --name u1-pg -e POSTGRES_USER=wuala -e POSTGRES_PASSWORD=wuala -e POSTGRES_DB=wuala_test -p 55432:5432 postgres:16-alpine
docker run -d --rm --name u1-redis -p 56379:6379 redis:7-alpine
cd backend
TEST_DATABASE_URL=postgres://wuala:wuala@127.0.0.1:55432/wuala_test \
TEST_REDIS_URL=redis://127.0.0.1:56379/15 python -m pytest -q      # 336 passed (~3,7 min)
docker stop u1-pg u1-redis
```
Valida en motores reales:
- `select_for_update(skip_locked, of=self)` de la bandeja de entrada;
- los `UniqueConstraint` condicionales (alerta abierta por huella y contrato habilitado por clave);
- `cache.add`/`incr` atómicos (nonce, bulkhead y rate por token).

`TEST_REDIS_URL` es nuevo en `config/settings_test.py`.

## 2. Worker real con broker (stack de compose)
`scripts/bt_smoke.py` (sin `--no-worker`) envía webhooks y espera a que los procese el worker de RabbitMQ:
- `contract.validate` y `conversation.open` → cola `ingest` → `done`;
- callback a loopback → cola `callbacks` → `exhausted` + alerta `callback.exhausted` (defensa SSRF activa).

## 3. En proceso (pytest)
- Webhook → ingesta → tarea eager → handler → servicios de conversaciones, alertas y contratos.
- Aprobación de una `Correction` → hook → completa el webhook → callback.
- WS `alert` a los agentes.
