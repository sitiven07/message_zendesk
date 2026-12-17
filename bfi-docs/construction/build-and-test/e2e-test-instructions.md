# Pruebas de extremo a extremo

## 1. Smoke funcional (RF-07) — backend ASGI real
```sh
backend/.venv/Scripts/python scripts/smoke_e2e.py     # Linux: backend/.venv/bin/python
```
Levanta uvicorn en un puerto libre con SQLite temporal (migrate + seed demo) y actúa como cliente y como agentes por HTTP/WS. **Resultado: 7/7 en ~30 s.**

1. `/health/` y `/api/health/ready/` (db, cache, channels = ok; CSP y X-Request-ID presentes).
2. Login JWT de `ana`; credencial errónea → 401.
3. Flujo informativo → «¿Se solucionó?» → sí → CSAT 5 → cerrado.
4. `WU-1235` cancelación automática (getOrder → getGrillaManagement → cancelOrder).
5. `WU-1234` corrección propuesta → asignada → aprobada por el agente → ejecutada → confirmación al cliente.
6. `ERR-1001` API caída (503 tras reintentos) → escalamiento.
7. Botón «asesor» → asignación → mensaje del agente → nota interna NO llega al cliente → transferencia → resolución → CSAT 4.

## 2. Smoke HTTP de la superficie visible (BT-SMOKE-01) — build de producción
Backend en :8000 + `npm run preview -w @wuala/widget` (:5173) + `npm run preview -w @wuala/agent-desk` (:5174). **Resultado: 12/12.**

| URL | Esperado | Resultado |
|---|---|---|
| `GET :8000/health/` | 200 · `ok` | ✅ |
| `GET :8000/api/health/ready/` | 200 · `"ready"` | ✅ |
| `GET :8000/admin/login/` | 200 · formulario CSRF | ✅ |
| `GET :8000/api/conversations/` sin token | 401 | ✅ |
| `POST :8000/api/widget/session/` | 201 · `token` | ✅ |
| `GET :5173/` y `:5173/?mode=full` | 200 · `#root` + bundle JS 200 (154 kB) | ✅ |
| `GET :5174/` | 200 · `#root` + bundle JS 200 (169 kB) | ✅ |
| `GET :5173/api/health/ready/` y `:5174/...` (proxy) | 200 | ✅ (tras corregir el proxy IPv6) |
| `WS :5173/ws/chat/` (proxy) | `hello` + 2 mensajes | ✅ |
| `WS :5174/ws/agent/` (proxy, JWT) | `hello` agente Ana | ✅ |

Además, `scripts/dev.ps1 run` (modo desarrollo con `--reload`): 6/6 URLs 200, incluido `/static/admin/css/base.css`.

La CSP de las SPA no la pone `vite preview`; la ponen los `nginx.conf` en las imágenes (revisar con `curl -I` tras desplegar).
