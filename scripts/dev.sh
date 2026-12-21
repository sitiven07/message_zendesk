#!/usr/bin/env sh
# Desarrollo local sin Docker.
#   scripts/dev.sh setup   → venv + dependencias (lock con hashes) + npm + migraciones + datos demo
#   scripts/dev.sh run     → backend :8000 + widget :5173 + panel :5174 (Ctrl+C detiene todo)
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
VENV="$ROOT/infra/backend/.venv"
PY="$VENV/bin/python"

load_env() {
  [ -f "$ROOT/.env.local" ] || cp "$ROOT/.env.local.example" "$ROOT/.env.local"
  set -a
  # shellcheck disable=SC1091
  . "$ROOT/.env.local"
  set +a
}

setup() {
  [ -x "$PY" ] || python3 -m venv "$VENV"
  "$PY" -m pip install -q --upgrade pip
  "$PY" -m pip install -q --require-hashes -r "$ROOT/infra/backend/requirements-dev.txt"
  (cd "$ROOT" && npm install --no-audit --no-fund)
  load_env
  (cd "$ROOT/infra/backend" && "$PY" manage.py migrate --noinput && "$PY" manage.py seed_support --demo)
  echo "Listo. Ejecuta: scripts/dev.sh run"
}

run() {
  load_env
  trap 'kill 0' INT TERM EXIT
  (cd "$ROOT/infra/backend" && "$PY" -m uvicorn config.asgi:application --reload --port 8000) &
  (cd "$ROOT" && npm run dev:widget) &
  (cd "$ROOT" && npm run dev:desk) &
  echo "Widget http://localhost:5173 · Panel http://localhost:5174 (ana / wuala1234) · Admin http://localhost:8000/admin"
  wait
}

case "${1:-run}" in
  setup) setup ;;
  run) run ;;
  *) echo "uso: $0 [setup|run]" >&2; exit 2 ;;
esac
