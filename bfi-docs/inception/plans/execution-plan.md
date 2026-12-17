# Plan de Ejecución — wuala-support

## Resumen del Análisis Detallado

### Alcance de la Transformación (brownfield)
- **Tipo**: cambios de aplicación en varios componentes, **sin** transformación arquitectónica ni de despliegue.
- **Cambios principales**: resiliencia de las tareas Celery (reintentos, escalamiento y barrido), idempotencia de las correcciones, endurecimiento de la configuración y la seguridad, validación de entradas y reglas, resiliencia del cliente OpenAPI, readiness, modo local sin Docker, tests (PBT, Vitest, smoke E2E), tooling (ruff, eslint, prettier, pip-tools) y GitLab CI.
- **Componentes relacionados**: `backend/` (config, conversations, knowledge, integrations, accounts), `packages/support-sdk`, `apps/agent-desk`, `apps/widget` (solo nginx/CSP y lint), raíz (Makefile, CI, README, .gitignore).

### Evaluación del Impacto
- **Cambios visibles para el usuario**: mínimos. El cliente ya no ve casos atascados ni "Error interno"; el admin pide MFA en producción.
- **Cambios estructurales**: no. Se añaden módulos pequeños (`integrations/resilience.py`, `integrations/schemas.py`, `config/logging.py`, `config/health.py`) dentro de los límites existentes.
- **Cambios del modelo de datos**: sí, **aditivos**: `Correction.idempotency_key` (único, nulo), estado `running` ya existente y tablas de `django-otp`.
- **Cambios de API**: aditivos: `GET /api/health/ready/`. Errores 400 donde antes había 500. El protocolo WS es compatible (`ack ok=false code=invalid`).
- **Impacto en los NFR**: sí: seguridad, resiliencia, observabilidad y calidad.

### Relaciones entre Componentes
- **Componente principal**: `backend/`. Tipo de cambio: menor (compatible). Prioridad: crítica.
- **Componentes compartidos**: `packages/support-sdk`. Solo tests y lint; menor.
- **Componentes dependientes**: `apps/agent-desk` y `apps/widget`. Tests, lint y CSP en nginx; menor.
- **Componentes de soporte**: Makefile, `.gitlab-ci.yml`, README y `.env.local.example`. Configuración.

### Evaluación de Riesgo
- **Nivel de riesgo**: medio (varios componentes y lógica concurrente de tareas).
- **Complejidad de rollback**: fácil. Respaldo completo del código original (P9) y migraciones aditivas.
- **Complejidad de pruebas**: moderada (regresión de 19 tests + nuevos tests + smoke E2E real).

## Visualización del Workflow

```mermaid
flowchart TD
    Start(["Solicitud del usuario"])

    subgraph INCEPTION["🔵 INCEPTION PHASE"]
        WD["Workspace Detection<br/><b>COMPLETED</b>"]
        RE["Reverse Engineering<br/><b>COMPLETED</b>"]
        RA["Requirements Analysis<br/><b>COMPLETED</b>"]
        US["User Stories<br/><b>SKIP</b>"]
        WP["Workflow Planning<br/><b>COMPLETED</b>"]
        AD["Application Design<br/><b>SKIP</b>"]
        UG["Units Generation<br/><b>SKIP</b>"]
    end

    subgraph CONSTRUCTION["🟢 CONSTRUCTION PHASE"]
        FD["Functional Design<br/><b>EXECUTE</b>"]
        NFRA["NFR Requirements<br/><b>EXECUTE</b>"]
        NFRD["NFR Design<br/><b>SKIP</b>"]
        ID["Infrastructure Design<br/><b>SKIP</b>"]
        CG["Code Generation<br/>Planning + Generation<br/><b>EXECUTE</b>"]
        BT["Build and Test<br/><b>EXECUTE</b>"]
    end

    subgraph OPERATIONS["🟡 OPERATIONS PHASE"]
        OPS["Operations<br/><b>PLACEHOLDER</b>"]
    end

    Start --> WD
    WD --> RE
    RE --> RA
    RA -.-> US
    RA --> WP
    WP -.-> AD
    WP -.-> UG
    WP --> FD
    FD --> NFRA
    NFRA -.-> NFRD
    NFRA -.-> ID
    NFRA --> CG
    CG --> BT
    BT -.-> OPS
    BT --> End(["Completo"])

    style WD fill:#4CAF50,stroke:#1B5E20,stroke-width:3px,color:#fff
    style RE fill:#4CAF50,stroke:#1B5E20,stroke-width:3px,color:#fff
    style RA fill:#4CAF50,stroke:#1B5E20,stroke-width:3px,color:#fff
    style WP fill:#4CAF50,stroke:#1B5E20,stroke-width:3px,color:#fff
    style CG fill:#4CAF50,stroke:#1B5E20,stroke-width:3px,color:#fff
    style BT fill:#4CAF50,stroke:#1B5E20,stroke-width:3px,color:#fff
    style FD fill:#FFA726,stroke:#E65100,stroke-width:3px,stroke-dasharray: 5 5,color:#000
    style NFRA fill:#FFA726,stroke:#E65100,stroke-width:3px,stroke-dasharray: 5 5,color:#000
    style US fill:#BDBDBD,stroke:#424242,stroke-width:2px,stroke-dasharray: 5 5,color:#000
    style AD fill:#BDBDBD,stroke:#424242,stroke-width:2px,stroke-dasharray: 5 5,color:#000
    style UG fill:#BDBDBD,stroke:#424242,stroke-width:2px,stroke-dasharray: 5 5,color:#000
    style NFRD fill:#BDBDBD,stroke:#424242,stroke-width:2px,stroke-dasharray: 5 5,color:#000
    style ID fill:#BDBDBD,stroke:#424242,stroke-width:2px,stroke-dasharray: 5 5,color:#000
    style OPS fill:#BDBDBD,stroke:#424242,stroke-width:2px,stroke-dasharray: 5 5,color:#000
    style Start fill:#CE93D8,stroke:#6A1B9A,stroke-width:3px,color:#000
    style End fill:#CE93D8,stroke:#6A1B9A,stroke-width:3px,color:#000
    style INCEPTION fill:#BBDEFB
    style CONSTRUCTION fill:#C8E6C9
    style OPERATIONS fill:#FFF59D

    linkStyle default stroke:#333,stroke-width:2px
```

Alternativa en texto: Workspace Detection → Reverse Engineering → Requirements Analysis → Workflow Planning (completadas) → Functional Design → NFR Requirements → Code Generation → Build and Test. Se omiten User Stories, Application Design, Units Generation, NFR Design e Infrastructure Design.

## Fases a Ejecutar

### 🔵 INCEPTION PHASE
- [x] Workspace Detection (COMPLETED)
- [x] Reverse Engineering (COMPLETED)
- [x] Requirements Analysis (COMPLETED)
- [x] User Stories (SKIPPED). **Razón**: hardening interno sin funcionalidades nuevas para el usuario; los escenarios ya están en RF-07.
- [x] Execution Plan (IN PROGRESS)
- [ ] Application Design: **SKIP**. **Razón**: los cambios quedan dentro de los componentes existentes. Los módulos auxiliares nuevos (resiliencia, esquemas, logging, health) son detalle de implementación y se especifican en Functional Design.
- [ ] Units Generation: **SKIP**. **Razón**: se trabaja como **una sola unidad** (`wuala-support-hardening`), con una secuencia de bloques ordenada dentro del plan de Code Generation (ver más abajo).

### 🟢 CONSTRUCTION PHASE
- [ ] Functional Design: **EXECUTE**. **Razón**: hay lógica de negocio nueva con estado: la máquina de estados de `Correction` con idempotencia, la política de reintentos y escalamiento con barrido, el circuit breaker, el rate limiter y el esquema de reglas y facts. Además, identificación de propiedades PBT (PBT-01) y lo que el modelo de seguridad exige del dominio.
- [ ] NFR Requirements: **EXECUTE**. **Razón**: decisiones de stack que exigen las reglas activas: Hypothesis y fast-check (PBT-09), django-otp (MFA), pip-tools, ruff, eslint, prettier, Vitest + MSW, logging JSON, pip-audit y CycloneDX. También los valores concretos de seguridad (CSP, HSTS, throttles).
- [ ] NFR Design: **SKIP**. **Razón**: los patrones NFR (circuit breaker, rate limit, reintentos, logging con correlación, cabeceras) quedan concretados en Functional Design (resiliencia) y en NFR Requirements (configuración). Una etapa aparte los duplicaría.
- [ ] Infrastructure Design: **SKIP**. **Razón**: no hay infraestructura nueva (sin IaC ni nube). La CI es tooling y se genera en Code Generation. Docker Ops está desactivada.
- [ ] Code Generation: **EXECUTE (SIEMPRE)**. Incluye compilar y correr el gate AGATE (`infra/ci/architecture-gate.sh`).
- [ ] Build and Test: **EXECUTE (SIEMPRE)**. Suite real + smoke E2E + verificación HTTP de las URLs (BT-SMOKE).

### 🟡 OPERATIONS PHASE
- [ ] Operations: PLACEHOLDER.

## Secuencia de Cambios por Paquete (dentro de Code Generation)
0. **Respaldo** del código original en `liquidador/wuala-support.bak-<fecha>/` (P9: sin git).
1. **Tooling base del backend**: `requirements.in` + lock, `pyproject.toml` (ruff/pytest) y `.env.local.example`. Va primero porque las dependencias nuevas (django-otp, hypothesis) las necesitan los pasos siguientes.
2. **Configuración y seguridad**: settings seguros + perfil de desarrollo, logging JSON y correlación, cabeceras, throttles, validadores, MFA en el admin, handler de errores y readiness.
3. **Resiliencia de integraciones**: cliente con cierre, rate limiter, circuit breaker y `Retry-After`; idempotencia de `Correction` (migración aditiva).
4. **Tareas**: reintentos y escalamiento terminal, barrido de casos atascados (beat) y escalamiento si el broker no está disponible.
5. **Validación**: entradas REST/WS y CSAT; esquema de reglas y facts (admin + API).
6. **Tests del backend**: unitarios e integración por RF + PBT con Hypothesis; regresión de los 19.
7. **Frontend**: Vitest + fast-check + MSW (SDK, store, api), eslint + prettier, CSP en nginx.
8. **Operación local y CI**: Makefile/scripts de desarrollo (también para PowerShell), smoke E2E, `.gitlab-ci.yml`, README, `.gitignore` y eliminación de `dump.rdb`.
9. **Gate AGATE** + suite completa (G2).

**Estrategia**: secuencial. El backend (1 a 6) es el camino crítico, y el frontend (7) es independiente salvo el lint compartido. **Puntos de prueba**: suite pytest después de 3, 4, 5 y 6; Vitest y build después de 7; smoke E2E en Build and Test.

## Duración Estimada
- **Etapas restantes**: 4 (Functional Design, NFR Requirements, Code Generation y Build and Test).
- **Duración estimada**: una sesión de trabajo larga. La parte más extensa es Code Generation (unos 40-60 archivos tocados o creados).

## Criterios de Éxito
- **Objetivo principal**: wuala-support funciona en local de punta a punta y cumple las buenas prácticas acordadas.
- **Entregables clave**: código corregido, tests (pytest, PBT, Vitest), smoke E2E, CI, README de modo local y artefactos BFI.
- **Puertas de calidad**: pytest verde (0 errores de colección); Vitest verde; `ruff`, `eslint`, `prettier` y `tsc` limpios; `vite build` OK; `manage.py check --deploy` sin avisos con el perfil de producción; `makemigrations --check` limpio; gate AGATE verde; smoke E2E verde; URLs verificadas por HTTP.
- **Pruebas de integración**: backend real + cliente y agente simulados por WebSocket.
- **Preparación operativa**: readiness, logs JSON con `request_id` y eventos de seguridad registrados.
