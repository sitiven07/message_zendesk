# Decisiones de Stack — wuala-support-hardening

| Necesidad | Decisión | Alternativa descartada | Motivo |
|---|---|---|---|
| PBT Python (PBT-09) | **Hypothesis** ≥ 6.100 | — | Maduro, shrinking, semilla, plugin de pytest |
| PBT TS (PBT-09) | **fast-check** ^3 | — | Integración con Vitest, shrinking, semilla |
| Tests TS (FE-QA-05) | **Vitest** ^2 (runner único en la raíz del workspace) + `@vitest/coverage-v8` | Jest | Nativo de Vite; Vitest 2 es compatible con Node 18 (Node local) |
| Mock de red (FE-QA-06) | **MSW** ^2 (`msw/node`) | fetch mock manual | Intercepta a nivel de red; escenarios 400/401/500 |
| WebSocket falso | doble propio en el test (clase `FakeWebSocket`) | `mock-socket` | Sin dependencia extra; controla los eventos |
| MFA del admin | **django-otp** (TOTP) + `OTPAdminSite` condicional | django-two-factor-auth | Más ligero; no exige flujos de UI nuevos |
| Lock de Python (SECURITY-10, DJ-ASYNC-05) | **pip-tools** (`pip-compile --generate-hashes`) a partir de `requirements.in` / `requirements-dev.in` | Poetry/uv | Mantiene `requirements.txt` (Dockerfile sin cambios) |
| Lint/format Python | **ruff** (lint + format) configurado en `pyproject.toml` | flake8 + black | Una sola herramienta, rápida |
| Lint/format TS | **eslint** ^9 (flat config, `typescript-eslint`, `eslint-plugin-react-hooks`) + **prettier** ^3 | — | Estándar; eslint 9 funciona con Node ≥ 18.18 |
| Logging JSON | `logging.Formatter` propio (`config/logging.py`), sin dependencia | python-json-logger | Cero dependencias; campos controlados y enmascarado |
| Request id | middleware propio (`X-Request-ID` entrante o uuid4) + `contextvars`; propagado a Celery por cabeceras de tarea | django-guid | Sin dependencia; cubre HTTP, WS y tareas |
| CSP del backend | middleware propio (cabecera fija) | django-csp | Política simple y fija; sin dependencia |
| Throttle de login | `ScopedRateThrottle` de DRF + throttle por username | django-axes | Ya disponible en DRF |
| Auditoría de dependencias | **pip-audit**, `npm audit` | Safety | Oficial de PyPA |
| SBOM | **cyclonedx-py** (Python), **@cyclonedx/cyclonedx-npm** (npm) en CI | Syft | Formato estándar, sin binarios extra |
| Servidor ASGI local | **uvicorn** (ya dependencia) | daphne | Mismo servidor que en Docker |
| CI | **GitLab CI** con imágenes de tag fijo | GitHub Actions | Elegido en P7 |

Versiones exactas: las fija el lock (`requirements.txt` con hashes y `package-lock.json`) durante Code Generation; se registran en el resumen de código.

Dependencias nuevas de runtime del backend: **solo `django-otp`** (y `qrcode` opcional para mostrar el TOTP en el admin). El resto son dependencias de desarrollo o de CI.
