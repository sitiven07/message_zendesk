# Requisitos — wuala-support: funcionamiento local, robustez y buenas prácticas

## 1. Análisis de intención
- **Solicitud del usuario**: "generar wuala-sopport funcione y tenga buenas practicas, realziar todo el proceso de validacion de forma locar y de funcionalidad"
- **Tipo**: mejora + corrección de bugs + hardening (brownfield).
- **Alcance**: varios componentes (backend Django, SDK, widget, panel, tooling/CI).
- **Complejidad**: moderada.
- **Profundidad**: estándar.
- **Fuentes**: ingeniería inversa (`bfi-docs/inception/reverse-engineering/`), respuestas en `requirement-verification-questions.md` y `requirement-followup-questions.md`. No existe `resources/`.

## 2. Decisiones del usuario (resumen)
| # | Decisión |
|---|---|
| P1 | Validación local **sin Docker**: backend ASGI + widget + panel con SQLite, canales en memoria y Celery síncrono |
| P2 | Corregir hallazgos **altos 🔴 + medios 🟠** |
| P3 | Tests del backend + typecheck/build del frontend + **prueba de humo E2E automatizada por WebSocket** (sin Playwright) |
| P4 | Reintentos con backoff (máx. 2) y luego escalar a un humano; barrido que escala casos atascados **> 1 minuto** |
| P5 | Configuración **segura por defecto** + perfil de desarrollo explícito |
| P6 | `requirements.in` + lock `requirements.txt` (pip-tools) |
| P7 | `ruff` + `eslint`/`prettier` + **GitLab CI** |
| P8 | Vitest para el SDK y el reducer del panel |
| P9 | **Sin git**: respaldo del código original fuera del proyecto antes de modificarlo |
| P10 | Compatibilidad del **protocolo WS, la API REST y los textos del bot**; solo migraciones **aditivas** |

## 3. Requisitos funcionales

### RF-01 Arranque y operación local sin Docker
- RF-01.1 Un comando documentado (`make dev-setup`, `make dev`, o su equivalente en PowerShell para Windows) instala las dependencias, migra, carga la semilla demo y levanta el backend ASGI, el widget y el panel.
- RF-01.2 El perfil de desarrollo (`.env.local` de ejemplo) activa `DEBUG`, SQLite, `InMemoryChannelLayer`, `LocMemCache` y **`CELERY_TASK_ALWAYS_EAGER=1`**, de modo que el bot, las integraciones simuladas y la asignación funcionen sin RabbitMQ ni Redis.
- RF-01.3 Si se publica una tarea y el broker no está disponible, el sistema **no deja el caso atascado**: registra el error y aplica RF-02 (escalar).
- RF-01.4 El README documenta el modo local, las credenciales demo y los pedidos de prueba.

### RF-02 Casos nunca atascados (IA e integraciones)
- RF-02.1 `generate_ai_answer` y `run_operation` reintentan ante errores transitorios, como máximo **2 veces**, con backoff exponencial y jitter.
- RF-02.2 Agotados los reintentos, o ante un error no transitorio, el caso **se escala a un humano** con el motivo, el evento en la línea de tiempo y un log de error (estado terminal persistido).
- RF-02.3 Una tarea periódica (beat) escala todo caso que lleve **más de 60 s** (configurable con `SUPPORT_STUCK_ESCALATE_SECONDS`) en `awaiting_ai` o `awaiting_operation`.
- RF-02.4 Los resultados tardíos de una tarea ya escalada se descartan (se mantiene la secuencia `seq`).

### RF-03 Correcciones idempotentes en la API de Wuala
- RF-03.1 Antes de cualquier llamada de **escritura**, `run_operation` persiste la `Correction` en estado `running` con una **clave de idempotencia** única (conversación + secuencia + regla).
- RF-03.2 Si la tarea se reentrega y encuentra la `Correction` ya en `running`/`executed`/`failed`, **no vuelve a llamar** a la API: continúa desde el estado persistido. Un `running` huérfano se escala a un humano para que lo revise.
- RF-03.3 La clave de idempotencia se envía a Wuala en la cabecera `Idempotency-Key`.
- RF-03.4 Las escrituras **no** se reintentan automáticamente. Solo las lecturas (facts) se reintentan.
- RF-03.5 `execute_correction` mantiene su guarda actual (solo desde `approved`) y también envía `Idempotency-Key`.

### RF-04 Validación de entradas (sin respuestas 500 por entradas inválidas)
- RF-04.1 Los parámetros REST `limit`, `before` y `status` se validan (tipo y rango): si no son válidos devuelven 400 con un mensaje, nunca 500.
- RF-04.2 El CSAT solo acepta 1-5. Un valor malformado o fuera de rango se trata como "no calificó" (comportamiento actual del flujo), nunca como error.
- RF-04.3 Los comandos WS con `conversation_id`/`correction_id` no numéricos o ausentes devuelven `ack ok=false code=invalid` (no `server_error`).
- RF-04.4 Los mensajes del cliente y del agente, las notas y los motivos tienen longitud máxima validada (ya existe 4000/2000; se valida también `value` y `client_msg_id`).

### RF-05 Validación de reglas y facts configurables
- RF-05.1 `CorrectionRule.conditions/params/body` y `Topic.facts` se validan contra un esquema al guardar (admin y API): operador válido, `fact` obligatorio, `name`/`operation` obligatorios y `operation_id` existente en el spec cuando `action=api`.
- RF-05.2 Una regla inválida no se puede guardar. Las reglas existentes de la semilla pasan la validación.

### RF-06 Recursos HTTP de integraciones
- RF-06.1 El cliente OpenAPI se cierra siempre (context manager) y tiene timeout explícito.
- RF-06.2 **Rate limiting saliente** configurable por proveedor (`WUALA_API_RATE`, por defecto `10/s`), con valor documentado y pendiente de ajustar al límite real publicado por Wuala.
- RF-06.3 **Aislamiento de fallos**: circuit breaker por proveedor (se abre tras N fallos consecutivos y deja pasar una prueba tras un enfriamiento). Mientras está abierto, el caso se escala sin esperar al timeout.
- RF-06.4 Las respuestas `429`/`5xx` se manejan explícitamente y se respeta `Retry-After` en los reintentos de lecturas.
- RF-06.5 La llamada al LLM (`ai.py`) usa el mismo patrón de timeout y fallback (ya degrada al artículo) y cierra su cliente.

### RF-07 Prueba de humo de punta a punta (validación funcional)
Un script automatizado levanta el **backend ASGI real** (uvicorn) en local y actúa como **cliente (widget)** y como **agente (panel)** por HTTP y WebSocket. Verifica:
1. `/health/` y `/api/health/ready/` responden 200 con contenido.
2. Login JWT del agente demo.
3. Flujo informativo: menú → categoría → tema → respuesta del artículo → "sí" → CSAT → cerrado.
4. Cancelación automática (`WU-1235`): corrección `executed` y mensaje al cliente.
5. Corrección con aprobación (`WU-1234`): `proposed` → asignada al agente → el agente aprueba → `executed` → el cliente recibe la confirmación.
6. API caída (`ERR-1001`): escala a la cola.
7. "Asesor" → asignación → mensaje del agente al cliente → nota interna que **no** llega al cliente → transferencia → resolución → CSAT.
8. Las URLs del widget (5173) y del panel (5174) sirven su `index.html` (build de producción o dev) con HTTP 200 (mandato BT-SMOKE).

### RF-08 Readiness
- RF-08.1 Nuevo endpoint `GET /api/health/ready/` que comprueba la BD (`ensure_connection`), la caché y la capa de canales, sin shell. Devuelve 200 o 503 con un detalle genérico. `/health/` se mantiene como liveness (compatibilidad).

## 4. Requisitos no funcionales

### RNF-01 Seguridad (Security Baseline activa)
- Configuración segura por defecto: `DEBUG=False`, `SECRET_KEY` obligatoria (error de arranque si falta fuera de desarrollo), `ALLOWED_HOSTS` y `CORS` desde el entorno sin comodines, `CORS_ALLOW_ALL_ORIGINS` eliminado.
- Producción: `SECURE_SSL_REDIRECT`, HSTS de 1 año, cookies `Secure`/`HttpOnly`/`SameSite`, `SECURE_PROXY_SSL_HEADER`, `X-Content-Type-Options`, `X-Frame-Options=DENY`, `Referrer-Policy` y **CSP** (backend y nginx de las SPAs, sin `unsafe-inline`).
- Validadores de contraseña de Django activados (mínimo 8 caracteres, contraseñas comunes, similitud con el usuario y solo numéricas).
- **Protección contra fuerza bruta** en `/api/auth/token/` (throttle por IP y por usuario) y en el login del admin.
- **MFA (TOTP) obligatoria para el admin de Django** (`django-otp`) en producción; se puede desactivar en el perfil de desarrollo.
- Manejador de errores global de DRF que devuelve mensajes genéricos y registra la excepción. En WS se mantiene `server_error` genérico.
- Logging estructurado (JSON) con `request_id`/correlación (middleware + id en tareas Celery), sin tokens ni PII sensible (filtro que enmascara `token`, `password`, `authorization`, email y teléfono).
- Eventos de seguridad (login fallido, 401/403, throttling, WS rechazado) registrados en el logger `security` con nivel WARNING, como base para las alertas.
- Supply chain: lock de Python (pip-tools) y npm (`package-lock.json`), `pip-audit` + `npm audit` en CI, **SBOM CycloneDX** en CI, imágenes Docker con tag fijado (sin `latest`).
- Credenciales demo (`wuala1234`) **solo** con `seed_support --demo`, que se niega a correr con `DEBUG=False` salvo con un flag explícito.

### RNF-02 Django/DRF (capas Seguridad, Async y Modelado)
- DJ-SEC-01..07, DJ-ASYNC-01..05 y DJ-MODEL-01..04 se cumplen. DJ-SEC-06 (webhooks) es N/A: no hay webhooks entrantes.
- Las capas Arquitectura y Contratos API están **omitidas** (capas OFF).

### RNF-03 Resiliencia asíncrona e integraciones (AIN-RES, INT-OUT)
- Idempotencia por correlación (RF-03), reintentos acotados (RF-02, RF-06), estado terminal persistido + log de alerta (RF-02.2) y aislamiento de terceros (RF-06).

### RNF-04 Calidad y pruebas
- Backend: suite pytest **verde, 0 errores de colección**, con los tests nuevos para cada RF y regresión de los 19 actuales.
- **PBT (modo parcial)** con **Hypothesis** (Python) y **fast-check** (TS) para las funciones puras `render`, `lookup`, `condition_ok`, `normalize`, `_match_option`, `mergeMessages` y `lastMessageId`. Semilla registrada y tests separados (`test_*_properties.py` / `*.properties.test.ts`).
- Frontend: Vitest (runner único en el workspace) para el SDK (`messages`, `SupportSocket` con WebSocket falso) y `store.ts`; tests de `api.ts` (refresh y 401) con MSW, incluidos errores 400/401/500.
- Linters: `ruff check` + `ruff format --check` sin errores; `eslint` + `prettier --check` sin errores; `tsc --noEmit` y `vite build` OK en los tres paquetes.
- Smoke E2E (RF-07) verde en local.

### RNF-05 Compatibilidad
- Sin cambios incompatibles en el protocolo WS, los endpoints REST ni los textos del bot. Los tests existentes siguen pasando sin modificar sus aserciones.
- Migraciones solo aditivas (p. ej. `Correction.idempotency_key` único y nulo para los registros existentes).

### RNF-06 Operabilidad y tooling
- `requirements.in`/`requirements-dev.in` + lock con hashes; `pyproject.toml` con configuración de ruff y pytest.
- `.gitlab-ci.yml`: stages `lint` → `test` (backend + frontend) → `build` → `security` (pip-audit, npm audit, SBOM).
- `.gitignore` incluye `dump.rdb`, `.env.local`, `db.sqlite3` y `.venv`.

## 5. Excepciones a reglas que requieren tu aprobación (mandato CONSEQ)
| Regla | Excepción propuesta | Consecuencia (en primera persona) |
|---|---|---|
| FE-QA-03 (E2E en navegador por rol) | Sustituida por el smoke E2E vía WebSocket/HTTP (RF-07), según tu respuesta P3 | **No podrás** detectar regresiones visuales ni de interacción en el navegador (clics, render de botones) **sin** añadir Playwright más adelante |
| FE-QA-04 (Storybook + regresión visual) | N/A: no hay design system compartido (`src/ui/`) | No aplica mientras no exista una librería de componentes compartida |
| FE-QA-01/06 (testing por capa domain/data/presentation, 100 % de ramas de casos de uso) | Adaptada: las SPAs no tienen capas verticales (FE-ARCH OFF). Se exige el **100 % de ramas** en `support-sdk/messages.ts` y `agent-desk/store.ts` y MSW en `api.ts` | **No podrás** exigir cobertura por capa **sin** reestructurar las SPAs en módulos verticales |
| SECURITY-01/02/06/07 y la parte de infraestructura de SECURITY-14 (cifrado de los almacenes, logs de acceso del balanceador, IAM, red, retención y alertas en la plataforma de logs) | N/A en este alcance: no hay IaC ni nube definida. Queda documentado como checklist de despliegue en el README | **No podrás** dar por cumplido el baseline en producción **sin** aplicar esa checklist en la plataforma donde se despliegue |
| SECURITY-12 (MFA para todos los usuarios) | MFA **obligatoria solo para el admin** de Django. Los agentes del panel siguen con usuario y contraseña + JWT + fuerza bruta mitigada | **No podrás** exigir un segundo factor a los agentes del panel **sin** una iteración adicional (TOTP en el login JWT) |
| INT-OUT-01 (límite igual o inferior al publicado) | Límite saliente configurable con un valor por defecto de `10/s`, porque no conozco el límite real de Wuala | **No podrás** garantizar que no se supera la cuota de Wuala **sin** fijar `WUALA_API_RATE` con el valor real |

## 6. Fuera de alcance
- Hallazgos bajos 🟡 no cubiertos arriba: `resume_token` del widget y la decisión de suscripción a grupos *staff*, que solo se documenta. Los bajos que sí quedan dentro por las respuestas P6, P7 y P8: dependencias fijadas, linter/CI y tests del frontend. `dump.rdb` se ignora en `.gitignore` y se elimina el archivo.
- Ejecución de Docker Compose, despliegue y push a remotos.
- Rediseño de la interfaz, responsive, PWA y reestructuración arquitectónica (capas DJ-ARCH y DJ-API OFF).

## 7. Resumen de requisitos clave
1. Arranca y funciona en local sin Docker con un comando (RF-01).
2. Ningún caso se queda atascado: reintentar, escalar, y barrido de 60 s (RF-02).
3. Las correcciones en Wuala nunca se ejecutan dos veces (RF-03).
4. Entradas inválidas → 400/ack de error, nunca 500 (RF-04), y reglas validadas por esquema (RF-05).
5. Integraciones con timeout, rate limit, circuit breaker y `Retry-After` (RF-06).
6. Seguro por defecto, con MFA en el admin, logs estructurados y supply chain controlada (RNF-01).
7. Validación demostrable: pytest + PBT + Vitest + linters + build + **smoke E2E real** (RF-07, RNF-04).
