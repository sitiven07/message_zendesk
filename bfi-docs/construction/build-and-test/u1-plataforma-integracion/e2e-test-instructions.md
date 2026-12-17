# Pruebas de extremo a extremo: U1

## 1. Smoke funcional: `scripts/smoke_e2e.py` (13/13)
Los 7 escenarios previos siguen intactos. Escenarios nuevos:
- (8) integración y token por la API de supervisor;
- (9) webhook firmado `contract.validate` → `done/valid`;
- (10) duplicado → 200 con el mismo id; replay de la firma → 401;
- (11) `contract.execute order.cancel` → aprobación por WS → `done/executed` + callback firmado verificado;
- (12) `alert.raise` → evento WS;
- (13) latencia.

## 2. BT-SMOKE-01: `scripts/bt_smoke.py` (nuevo, reutilizable)
```sh
docker compose up -d --build && python scripts/bt_smoke.py          # stack completo: 21/21
.\scripts\dev.ps1 run   →   python scripts/bt_smoke.py --rabbit ""  # modo dev: 20/20
```

| URL | Esperado |
|---|---|
| `:8000/health/` y `:8000/api/health/ready/` | 200 · `ok` / `ready` |
| `:8000/admin/login/` | 200 · CSRF |
| `:8000/api/docs/` y `:8000/api/schema/` | 200 · Swagger / OpenAPI con `/api/v1/hooks/inbound/` |
| `:8000/api/conversations/` sin token | 401 · `detail` (formato legado intacto) |
| `:8000/api/v1/alerts/` sin token | 401 · envelope `not_authenticated` |
| `:8000/api/v1/hooks/inbound/` con token inválido | 401 · `invalid_token` + `WWW-Authenticate` |
| `:8000/api/widget/session/` + WS `:5173/ws/chat/` | 201 · token · `hello` |
| `:5173/` y `:5174/` | 200 · `#root` + bundle (compose: CSP de nginx) / módulo de entrada (Vite dev) |
| `:5173/api/health/ready/` y `:5174/api/health/ready/` | 200 por el proxy |
| `:5174/api/v1/ops/metrics` (JWT) y WS `:5174/ws/agent/` | 200 / `hello` por el proxy |
| `:8000/api/v1/contracts/` | 200 + `ETag` → 304 |
| `:15672/` (RabbitMQ UI, anunciada por compose) | 200 · «RabbitMQ» |
| Recorrido por el worker real | `ingest` → `done` (validate, open) · `callbacks` → `exhausted` + alerta |
