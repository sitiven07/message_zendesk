# Requisitos NFR — wuala-support-hardening

## Escalabilidad y rendimiento
- **NFR-P1**: sin regresión en el camino caliente del WS (envío de mensaje y publicación). El rate limiter y el circuit breaker solo actúan en los workers de integraciones.
- **NFR-P2**: el barrido de casos atascados hace **una** consulta indexada cada 30 s (máx. 200 filas); el coste es despreciable.
- **NFR-P3**: el logging JSON añade menos de 1 ms por petición (formatter síncrono, sin I/O de red en el proceso).

## Disponibilidad y confiabilidad
- **NFR-A1**: ningún caso queda más de 60 s + un ciclo del barrido (≤ 90 s) sin respuesta o escalamiento.
- **NFR-A2**: si Wuala está caído (circuito abierto), cada caso nuevo se escala en menos de 1 s, sin esperar al timeout de 15 s.
- **NFR-A3**: liveness `/health/` y readiness `/api/health/ready/` para el orquestador; readiness con timeout total ≤ 3 s.
- **NFR-A4**: cero ejecuciones duplicadas de escrituras en Wuala ante reentregas (BR-03/04, verificado con un test).

## Seguridad (Security Baseline + DJ-SEC)
| ID | Requisito | Valor |
|---|---|---|
| NFR-S1 | DEBUG | `False` por defecto; `True` solo con `DJANGO_ENV=local` |
| NFR-S2 | SECRET_KEY | obligatoria fuera de local (`ImproperlyConfigured`); ≥ 50 caracteres |
| NFR-S3 | ALLOWED_HOSTS / CORS / CSRF_TRUSTED_ORIGINS | desde el entorno, sin `*` fuera de local; `CORS_ALLOW_ALL_ORIGINS` eliminado |
| NFR-S4 | HTTPS | `SECURE_SSL_REDIRECT=True`, `SECURE_PROXY_SSL_HEADER`, HSTS `31536000` + `includeSubDomains`, cookies `Secure`/`HttpOnly`/`SameSite=Lax` (producción) |
| NFR-S5 | Cabeceras | `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, CSP `default-src 'self'` (en el backend vía middleware; en las SPAs vía nginx con `connect-src 'self' ws: wss:`). El admin de Django necesita `style-src 'self'` (sin inline) |
| NFR-S6 | Contraseñas | validadores de Django (8 caracteres, comunes, similitud, solo numéricas); hasher por defecto (PBKDF2) |
| NFR-S7 | Fuerza bruta | throttle de login: 5/min por IP, 10/h por username |
| NFR-S8 | MFA | TOTP en el admin con `ADMIN_REQUIRE_MFA` (por defecto ON fuera de local) |
| NFR-S9 | Errores | handler global de DRF: 500 → `{"detail":"Error interno"}` + `log.exception`; WS `server_error` genérico (existente) |
| NFR-S10 | Logs | JSON a stdout (recolectado por la plataforma; en local también legible) con `ts`, `level`, `logger`, `msg`, `request_id`; filtro que enmascara `password`, `token`, `authorization`, `secret` y emails/teléfonos |
| NFR-S11 | Eventos de seguridad | logger `security` (WARNING): login fallido, throttle, 401/403 de DRF, WS rechazado 4401 |
| NFR-S12 | Request size | `DATA_UPLOAD_MAX_MEMORY_SIZE` = 1 MB; frames WS: el body se trunca a 4000 (existente) y el JSON del WS se limita a 64 KB |
| NFR-S13 | Supply chain | lock con hashes (pip-tools) + `package-lock.json`; `pip-audit` y `npm audit --audit-level=high` en CI; SBOM CycloneDX (Python y npm) como artefacto de CI; imágenes con tag fijo (`python:3.12.8-slim`, `node:22.12-alpine`, `nginx:1.27.3-alpine`) |
| NFR-S14 | Datos demo | `seed_support --demo` bloqueado si `DEBUG=False` |

N/A en este alcance (excepción aprobada): SECURITY-01, 02, 06 y 07 y la parte de plataforma de SECURITY-14 (retención y alertas). Quedan en la checklist de despliegue del README.

## Mantenibilidad
- **NFR-M1**: `ruff check` + `ruff format --check` sin errores (backend); `eslint` + `prettier --check` sin errores (TS).
- **NFR-M2**: pytest con 0 errores de colección; Vitest verde; PBT con semilla reproducible (`--hypothesis-seed`, `fc.configureGlobal({seed})` y semilla impresa al fallar).
- **NFR-M3**: cobertura de ramas del 100 % en `support-sdk/src/messages.ts` y `agent-desk/src/store.ts` (FE-QA-06 adaptada); cobertura del backend reportada (sin umbral bloqueante salvo en los módulos nuevos `resilience.py` y `schemas.py` ≥ 90 %).
- **NFR-M4**: GitLab CI con stages `lint`, `test`, `build`, `security`; versiones de las herramientas fijadas.

## Usabilidad / operación local
- **NFR-U1**: `make dev-setup && make dev` (o `scripts/dev.ps1` en Windows) levanta todo en menos de 2 minutos con las dependencias ya descargadas.
- **NFR-U2**: el README tiene una sección "Modo local sin Docker" con las credenciales y los pedidos de prueba.
