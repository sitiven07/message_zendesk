# Instrucciones de construcción: U1 Plataforma de integración

## Prerrequisitos
- Python 3.12+ (local 3.13.1) y Node 18.20+ (local 18.20.5).
- Docker 29+ con Compose v2, para el stack completo y las pruebas con Postgres y Redis reales.
- Dependencias nuevas de U1 (con hash en los locks): `jsonschema 4.26.0`, `drf-spectacular 0.30.0` y `cryptography 51.0.1`.
- Variables nuevas: `FIELD_ENCRYPTION_KEY`, `INGEST_*`, `TOKEN_*`, `RETENTION_DAYS`, `BULKHEAD_*`, `CALLBACK_*`, `SLACK_ALERT_WEBHOOK_URL` y `ALERT_SILENCE_S`. Están todas en `.env.example`.
  - `FIELD_ENCRYPTION_KEY` es **obligatoria fuera de `DJANGO_ENV=local`**.

## Local sin Docker (Windows)
```powershell
.\scripts\dev.ps1 setup      # venv + deps con --require-hashes + npm + migrate + demo
.\scripts\dev.ps1 run        # :8000 backend · :5173 widget · :5174 panel
```
Si la base local es anterior a U1, `dev.ps1 setup` (o `manage.py migrate`) aplica las migraciones aditivas `alerts.0001`, `integrations.0003`, `contracts.0001` y `contracts.0002` (contratos semilla).

## Stack completo (Docker)
```sh
cp .env.example .env         # valores demo, solo locales
docker compose up -d --build
```
- El worker escucha `-Q default,ai,integrations,ingest,callbacks`.
- `migrate` aplica las migraciones y crea los usuarios demo.

## Verificación de la construcción
- `docker compose build`: 6 imágenes (backend, worker, beat, migrate, widget y agent-desk).
- `npm run build`: `apps/widget/dist` (151 kB) y `apps/agent-desk/dist` (165 kB).
- `manage.py check`, `makemigrations --check` y `spectacular --validate --fail-on-warn`: sin avisos.

## Resolución de problemas
- **`WUALA_OPENAPI_SPEC` o `SLACK_ALERT_WEBHOOK_URL` llegan con valor «# …» en Docker**:
  - Causa: Compose toma como valor el comentario en línea de una variable vacía.
  - Corregido en `.env.example` y protegido por el test `test_env_examples_have_no_inline_comment_on_empty_values`.
  - Un `.env` copiado antes del arreglo debe regenerarse.
- **`ImproperlyConfigured: FIELD_ENCRYPTION_KEY`** en producción. Generarla con:
  `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
