# Pruebas de seguridad

## Dependencias
```sh
cd backend
.venv/Scripts/python -m pip_audit -r requirements.txt --require-hashes --disable-pip     # runtime
.venv/Scripts/python -m pip_audit -r requirements-dev.txt --require-hashes --disable-pip # dev
.venv/Scripts/python -m cyclonedx_py requirements requirements.txt -o sbom-backend.json
npm audit --omit=dev           # dependencias que llegan al navegador
npm audit                      # incluye herramientas de desarrollo
```
| Chequeo | Resultado |
|---|---|
| pip-audit runtime / dev | ✅ sin vulnerabilidades conocidas |
| SBOM CycloneDX backend | ✅ 46 componentes |
| npm audit producción | ✅ 0 vulnerabilidades |
| npm audit completo | ⚠️ 10 (4 críticas, 1 alta, 5 moderadas), **todas de desarrollo**: vite 5 (dev server), vitest 2, tinypool, esbuild, minimatch/glob vía coverage-v8. No llegan al bundle ni a las imágenes. La corrección requiere vite ≥ 6.4.6 y vitest ≥ 4.1.11 (Node ≥ 20). Pendiente de decisión. |

## Pruebas automatizadas de seguridad (en la suite)
- Autenticación/autorización: 401 sin token, WS con token inválido cerrado (4401), throttle de login (6º intento → 429), MFA en admin fuera de local.
- Validación de entradas: REST (8 casos → 400), WS (JSON inválido, no-objeto, > 64 KB, `client_msg_id`/`value` inválidos), CSAT, esquema de reglas.
- Configuración: `check --deploy --fail-level WARNING` con perfil de producción (0 avisos) y arranque rechazado sin `SECRET_KEY`.
- Cabeceras: CSP, nosniff, Referrer-Policy, X-Request-ID; nota interna nunca enviada al cliente (smoke E2E 7).

## Fuera de alcance (checklist de infraestructura en el README)
TLS, cifrado en reposo, red privada, gestor de secretos, retención de logs y backups (SECURITY-01/02/06/07 y la parte de infraestructura de 14).
