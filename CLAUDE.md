# Workspace liquidador — wuala-support

Plataforma de soporte de Wuala (chat en tiempo real, bot con base de conocimiento, correcciones en la API de Wuala vía OpenAPI). Idioma: **español** en documentación y comunicación. Workflow BFI: estado en `bfi-docs/bfi-state.md`, bitácora en `bfi-docs/audit.md` (solo anexar).

## Estructura
- `infra/backend/`: Django 5.2 ASGI + DRF + Channels + Celery (`apps/conversations`, `apps/knowledge`, `apps/integrations`, `apps/alerts`, `apps/contracts`, `apps/omnichannel`, `apps/widgets`, `config/`). API v1 en `/api/v1/` (`config/urls_v1.py`), OpenAPI en `/api/docs/`
- `infra/apps/widget` (incluye `public/embed.js` y el bundle del iframe `vite.embed.config.ts`), `infra/apps/agent-desk`: React + Vite · `infra/packages/support-sdk`: cliente WS y tipos
- `infra/ci/architecture-gate.sh` (AGATE) · `.gitlab-ci.yml` · `scripts/` (dev, smoke)
- `bfi-docs/`: documentación (nunca código) · `wuala-support.bak-20261216/`: respaldo previo al hardening (no tocar)
- Repositorio git (P9 reemplazada en amendment-1): remoto `origin` = https://github.com/sitiven07/message_zendesk.git, rama `main`. Se hace commit + push antes de presentar cada puerta de aprobación. `.bfi/`, `.claude/` y el respaldo quedan fuera (.gitignore). Nunca subir `.env`/`.env.local`.

## Comandos verificados (desde `message_zendesk/`, Windows)
```powershell
.\scripts\dev.ps1 setup                                   # venv + deps con hashes + npm + migrate + demo
.\scripts\dev.ps1 run                                     # :8000 backend · :5173 widget · :5174 panel (ana / wuala1234)
cd infra\backend; ..\..\infra\backend\.venv\Scripts\python -m pytest -q    # 446 tests (Postgres+Redis: TEST_DATABASE_URL y TEST_REDIS_URL)
cd infra\backend; .venv\Scripts\python -m coverage run -m pytest -q; .venv\Scripts\python ..\..\scripts\coverage_gate.py   # NFR-M5
npm test                                                  # Vitest, 78 tests (umbral 100 % ramas; embed.js < 5 KB)
infra\backend\.venv\Scripts\python scripts\smoke_e2e.py  # E2E real, 19 escenarios
infra\backend\.venv\Scripts\python scripts\bt_smoke.py    # BT-SMOKE de un stack levantado (compose: 25; dev: --rabbit "")
sh infra/ci/architecture-gate.sh                          # AGATE, < 1 s
npm run build; npm run lint; npm run format:check; npm run typecheck
cd infra\backend; .venv\Scripts\python -m ruff check . ..\..\scripts; .venv\Scripts\python -m ruff format --check . ..\..\scripts
```
Linux/macOS: `make dev-setup`, `make dev`, `make test`, `make lint`, `make smoke`, `make gate`, `make lock`.

## Convenciones que el gate y los tests hacen cumplir
- Toda escritura de conversación pasa por `backend/apps/conversations/services.py`. Las tareas se encolan con `dispatch.safe_delay` (nunca `.delay` directo) y su cuerpo va en `dispatch.run_resilient`.
- Las llamadas salientes usan `integrations/resilience.py` (rate limit + circuit breaker + `retry_reads` solo en lecturas) y `timeout=` explícito (INT-OUT-01/02/03).
- Las escrituras a Wuala llevan `idempotency_key`. Una corrección `running` jamás se reejecuta (tampoco una ejecución de contrato `running`).
- Imports entre apps solo por fachada (`services`, `models`, `handlers`, `dispatch`, `resilience`…; AGATE-15). La ingesta del webhook no hace I/O externo (AGATE-16). Toda `@shared_task` tiene ruta en `CELERY_TASK_ROUTES` (AGATE-17).
- API v1: envelope `{"error":{"code","message","details?"}}` solo bajo `/api/v1/`; paginación por cursor. Tokens `wst_` solo se muestran una vez y se loguean enmascarados.
- Settings seguros por defecto: `DJANGO_ENV=production` salvo `.env.local`. Nada de `SECRET_KEY` literal, `DEBUG=True` ni `ALLOWED_HOSTS=*`.
- Sin `default=[]`/`{}` en modelos. Migraciones solo aditivas. Protocolo WS, API REST y textos del bot compatibles.
- `.env*.example`: nunca `KEY=   # comentario` en variables vacías (Compose toma el comentario como valor; hay test).
- Dependencias: editar `requirements*.in` y regenerar con `make lock` (uv universal + hashes). Nunca editar los `.txt` a mano.

## Ritual de cierre de cambio
pytest + Vitest + lint + `sh infra/ci/architecture-gate.sh` + `scripts/smoke_e2e.py` en verde, y luego una entrada en `bfi-docs/audit.md` con timestamp ISO.

## Ritual BFI (re-anclaje tras compactación)
Antes de CUALQUIER etapa, si el turno arrancó con un resumen:
1. Relee bfi-docs/bfi-state.md → ## Enforcement (criterios y formato completos).
2. Carga las reglas de las extensiones activas aplicables a la etapa.
3. Toda puerta de Construction exige el resumen compliant/non-compliant/N/A por regla.
   - Extensiones activas: Security Baseline (todas) · Django REST (Api solo /api/v1, Sec, Async, Model) · Async Integration (A, B, C, D) · Integrations (A INT-WHK, B INT-OUT, C) · Frontend (B, C) · PBT parcial (02, 03, 07, 08, 09)
   - Gate AGATE: infra/ci/architecture-gate.sh
   - Mandatos transversales (cada puerta): CONSEQ · BT-SMOKE · resto en bfi-state.md → ## Enforcement
