# BFI State

## Actualizaciones
- **Última comprobación**: 2026-12-16T20:41:23Z
- **Versión instalada**: 0.34.0
- **Última versión conocida en origen**: desconocida
- **Resultado**: sin-conexión

## Perfil de Usuario
- **Nombre/Nickname**: Harold Sanchez
- **Registrado**: 2026-12-16T20:43:44Z

## Project Information
- **Project**: wuala-support
- **Project Type**: Brownfield
- **Start Date**: 2026-12-16T21:16:28Z
- **Current Stage**: AMENDMENT-1 — CONSTRUCTION U2 Code Generation completa (esperando aprobación; siguiente: Build and Test de U2)

## Workspace State
- **Existing Code**: Yes
- **Programming Languages**: Python (Django 5.2), TypeScript (React + Vite)
- **Build System**: pip (requirements.txt), npm workspaces
- **Project Structure**: Monolito modular backend + 2 SPAs + SDK compartido (monorepo)
- **Reverse Engineering Needed**: Yes
- **Workspace Root**: c:/Users/sopor/OneDrive/Desktop/liquidador/wuala-support
- **Tooling local**: Python 3.13.1, Node 18.20.5, Docker 29.10.2 + Compose v5.8.1 (Postgres 16 y Redis 7 en contenedores para pruebas)

## Code Location Rules
- **Application Code**: wuala-support/ (brownfield, en su sitio; NEVER in bfi-docs/)
- **Documentation**: bfi-docs/ only

## Execution Plan Summary
- **Total Stages**: 13 (incl. Operations placeholder)
- **Stages to Execute**: Functional Design, NFR Requirements, Code Generation, Build and Test
- **Stages to Skip**: User Stories (hardening interno), Application Design (dentro de componentes existentes), Units Generation (unidad única), NFR Design (patrones en FD/NFR-Req), Infrastructure Design (sin infra nueva)

## Stage Progress
### 🔵 INCEPTION PHASE
- [x] Workspace Detection
- [x] Reverse Engineering (aprobado)
- [x] Requirements Analysis (aprobado)
- [x] User Stories - SKIP
- [x] Workflow Planning (aprobado)
- [ ] Application Design - SKIP
- [ ] Units Generation - SKIP

### 🟢 CONSTRUCTION PHASE (unidad única: wuala-support-hardening)
- [x] Functional Design - EXECUTE (aprobado)
- [x] NFR Requirements - EXECUTE (aprobado)
- [ ] NFR Design - SKIP
- [ ] Infrastructure Design - SKIP
- [x] Code Generation - EXECUTE (aprobado)
- [x] Build and Test - EXECUTE (aprobado)

### 🟡 OPERATIONS PHASE
- [ ] Operations - PLACEHOLDER

## Current Status
- **Amendment activo**: amendment-1 (alcance: integración por contratos, webhooks Bearer, alertas, omnicanal, iframe editable, consola, Postgres estrella) — preguntas en bfi-docs/amendments/amendment-1/amendment-1-questions.md
- **Lifecycle Phase**: OPERATIONS (placeholder)
- **Current Stage**: Workflow completo — Build and Test aprobado
- **Next Stage**: ninguna. Cambios futuros: MANT-01 (clasificar defecto/alcance) + audit.md + CTX-02 (CLAUDE.md)
- **Pendiente opcional**: actualizar Node 22 + Vite 6 + Vitest 4 (10 vulnerabilidades solo de desarrollo)

## Reverse Engineering Status
- [x] Reverse Engineering - Completado el 2026-12-16T21:24:59Z
- **Artifacts Location**: bfi-docs/inception/reverse-engineering/
- **Línea base**: 19 tests passed; check OK; sin migraciones pendientes; check --deploy 5 avisos

## Decisiones de alcance
- Validación local sin Docker (SQLite, InMemoryChannelLayer, Celery eager); smoke E2E WS/HTTP; sin Playwright.
- Hallazgos a corregir: altos + medios (+ lint/CI, lock, tests FE por P6-P8).
- Barrido de casos atascados: 60 s. Reintentos: 2 con backoff.
- P9 (sin git) REEMPLAZADA en amendment-1: repo origin=https://github.com/sitiven07/message_zendesk.git (main); push antes de cada puerta.
- Compatibilidad WS/REST/textos del bot; migraciones solo aditivas.

## Extension Configuration
| Extension | Enabled | Decided At |
|---|---|---|
| Security Baseline | Yes (todas las reglas; N/A infra documentados) | Requirements Analysis |
| Django REST | Yes — Arch: OFF, Api: ON (solo /api/v1, amendment-1), Sec: ON, Async: ON, Model: ON | Requirements Analysis (+A1) |
| Async Integration | Yes — Capas A, B, C, D (A1); E N/A local | Requirements Analysis (+A1) |
| Integrations | Yes — A (INT-WHK), B (INT-OUT), C (payloads) (A1) | Requirements Analysis (+A1) |
| Frontend | Yes — B (stack/estado) + C (FE-QA) (A1) | Requirements Analysis (+A1) |
| Property-Based Testing | Partial (PBT-02, 03, 07, 08, 09 bloqueantes) | Requirements Analysis |
| Docker Ops | No | Requirements Analysis |
| AI Agents | No | Requirements Analysis |
| Agent Platform | No | Requirements Analysis |
| Frontend Agent | No | Requirements Analysis |
| Frontend Responsive | No | Requirements Analysis |
| Frontend PWA | No | Requirements Analysis |
| Frontend BFF | No | Requirements Analysis |
| FastAPI/Async | No | Requirements Analysis |
| Data Pipeline | No | Requirements Analysis |
| MCP Server | No | Requirements Analysis |
| User Manual | No | Requirements Analysis |
| Project Topology | N/A (brownfield) | Requirements Analysis |

## Enforcement
<!-- Se sincroniza con ## Extension Configuration (CTX-RES-01) -->
- Extensiones activas (verificar en cada puerta): Security Baseline; Django REST [Api(/api/v1), Sec, Async, Model]; Async Integration [A, B, C, D]; Integrations [A, B, C]; Frontend [B, C]; PBT [Partial]
- Gate AGATE (ruta canónica): infra/ci/architecture-gate.sh (en wuala-support/)
- Formato de auditoría: input crudo + ISO 8601 + salida del gate verbatim (G2)

### Mandatos transversales vigentes
- CONSEQ — toda decisión que desactiva un default del stack enuncia "no podrás X sin Y" en la puerta (cada puerta de aprobación) → common/overconfidence-prevention.md
- BT-SMOKE — en la puerta de Build & Test, verifica por HTTP toda URL pública/anunciada (status + contenido) (puerta de Build & Test) → construction/build-and-test.md
- MANT — post-entrega, clasificar reporte (defecto/alcance); alcance → amendment por fichero, nunca en chat (Operations) → operations/operations.md
- CRIT-INPUT — input de resources/ que contradice seguridad/estándar se señala (Requirements Analysis; inactivo: no existe resources/) → common/input-criticism.md
- DJ-MODULES — N/A (capa Django Arquitectura OFF) → extensions/django-rest/django-rest.md
