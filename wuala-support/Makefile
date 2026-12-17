.PHONY: help up down dev-setup dev test test-backend test-frontend lint format smoke gate lock build typecheck cov-gate

PY ?= $(if $(wildcard backend/.venv/bin/python),backend/.venv/bin/python,python3)

help:          ## Lista los comandos
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | sed 's/:.*##/ →/'

# ---------------------------------------------------------------- Docker
up:            ## Stack completo en Docker (demo)
	docker compose up --build

down:
	docker compose down

# ---------------------------------------------------------------- Local sin Docker
dev-setup:     ## venv + deps con hashes + npm + migraciones + datos demo
	sh scripts/dev.sh setup

dev:           ## backend :8000 + widget :5173 + panel :5174
	sh scripts/dev.sh run

# ---------------------------------------------------------------- Calidad
test: test-backend test-frontend  ## Todas las pruebas

test-backend:  ## pytest + cobertura
	cd backend && ../$(PY) -m coverage run -m pytest -q && ../$(PY) -m coverage report

cov-gate:      ## Cobertura por archivo crítico (NFR-M5); requiere `make test-backend` antes
	cd backend && ../$(PY) ../scripts/coverage_gate.py

test-frontend: ## Vitest + cobertura (umbral 100 % ramas en messages/store)
	npm run test:coverage

typecheck:
	npm run typecheck

lint:          ## ruff + eslint + prettier + tsc
	cd backend && ../$(PY) -m ruff check . && ../$(PY) -m ruff format --check .
	npm run lint && npm run format:check && npm run typecheck

format:
	cd backend && ../$(PY) -m ruff format . && ../$(PY) -m ruff check --fix .
	npm run format

smoke:         ## E2E por HTTP/WS contra un servidor real (uvicorn + SQLite temporal)
	$(PY) scripts/smoke_e2e.py

gate:          ## Puerta de arquitectura (AGATE)
	sh infra/ci/architecture-gate.sh

build:
	npm run build

lock:          ## Regenera los locks universales con hashes (requiere `pip install uv`)
	cd backend && ../$(PY) -m uv pip compile --universal --fork-strategy fewest --python-version 3.12 --generate-hashes --no-strip-markers -o requirements.txt requirements.in
	cd backend && ../$(PY) -m uv pip compile --universal --fork-strategy fewest --python-version 3.12 --generate-hashes -o requirements-dev.txt requirements-dev.in
