# Instrucciones de construcción — wuala-support

## Prerrequisitos
- Python 3.12+ (validado con 3.13 en Windows; la imagen usa `python:3.12.8-slim`).
- Node ≥ 18.18 (validado con 18.20.5; la imagen usa `node:22.12-alpine`). **Recomendado: Node 22** (ver hallazgo de seguridad de desarrollo).
- Sin Docker para desarrollo local: SQLite, canales en memoria y Celery en línea.

## 1. Instalar dependencias y preparar la BD local
```powershell
.\scripts\dev.ps1 setup        # Windows (verificado: exit 0, 276 s desde cero)
```
```sh
sh scripts/dev.sh setup        # Linux/macOS (equivalente a `make dev-setup`)
```
Crea `backend/.venv` (instalado con `pip install --require-hashes`), `npm install`, copia `.env.local.example` a `.env.local`, migra y carga los datos demo.

## 2. Construir
```sh
npm run build                  # tsc --noEmit + vite build de widget y panel (verificado, ~24 s)
```
Artefactos: `apps/widget/dist` (154,7 kB JS · 50,4 kB gzip) y `apps/agent-desk/dist` (169,7 kB JS · 54,5 kB gzip).

Imágenes (CI/producción): `docker build backend/`, `docker build -f apps/widget/Dockerfile .`, `docker build -f apps/agent-desk/Dockerfile .` (tags base fijos; no se ejecutaron localmente porque P1 descarta Docker).

## 3. Ejecutar en local
```powershell
.\scripts\dev.ps1 run          # backend :8000 + widget :5173 + panel :5174 (verificado: 6 URLs 200)
```

## Resolución de problemas
- **`pip install --require-hashes` falla**: el lock es universal; regenerarlo con `make lock` (requiere `pip install uv`). No editar `requirements*.txt` a mano.
- **Proxy `/api` de Vite con error 500 / `ECONNREFUSED ::1:8000`**: Node resuelve `localhost` a IPv6. Ya corregido (el destino por defecto es `127.0.0.1:8000`); si se usa `BACKEND_URL`, usar `127.0.0.1`.
- **El backend no arranca: `DJANGO_SECRET_KEY es obligatoria`**: falta `DJANGO_ENV=local` (perfil de desarrollo) o, en producción, una clave de ≥ 50 caracteres.
- **`sh infra/ci/architecture-gate.sh` dice "no se encontró Python"**: corregido; el gate cae a `python` si `python3` es el atajo de Microsoft Store.
