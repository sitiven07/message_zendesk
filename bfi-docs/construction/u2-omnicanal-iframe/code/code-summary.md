# Resumen de código: U2 Omnicanal + iframe instalable (amendment-1)

- **Unidad**: U2, brownfield sobre `wuala-support/`. Depende de U1 (resiliencia, alertas, API v1 y caché).
- **Plan**: 22/22 pasos (`construction/plans/u2-omnicanal-iframe-code-generation-plan.md`).
- **Diseño funcional**: `construction/u2-omnicanal-iframe/functional-design/` (Q1–Q15 = A).
- **Respaldo previo al hardening**: `liquidador/wuala-support.bak-20261216/`. No se tocó.

## Verificación (G2)
| Chequeo | Resultado |
|---|---|
| AGATE (`infra/ci/architecture-gate.sh`) | ✅ VERDE: 0 reglas bloqueantes con fallas. AGATE-15: 95 objetivos; AGATE-16: 4 (incluye `omnichannel/ingest.py` y `api_v1.py`); AGATE-17: 6; FE-QA-06: 5 |
| pytest (SQLite) | ✅ 446 passed (336 previos intactos + 110 nuevos) |
| pytest contra **Postgres 16 + Redis 7 reales** (Docker) | ✅ 446 passed con `TEST_DATABASE_URL` y `TEST_REDIS_URL` (7 min 32 s) |
| Gate de cobertura por archivo (NFR-M5) | ✅ 41 archivos críticos. Omnicanal: 97,9–100 %; widgets: 98,2–100 % |
| ruff check + format | ✅ 148 archivos |
| `manage.py check` / `makemigrations --check` | ✅ sin problemas ni migraciones pendientes |
| OpenAPI (`spectacular --validate --fail-on-warn`) | ✅ exit 0, con 10 rutas nuevas bajo `/api/v1/` |
| Vitest | ✅ 78 passed (57 previos + 21 nuevos). 100 % de ramas en `theme.ts` y `embedBridge.ts`. `embed.js` minificado: 4976 bytes (< 5 KB) |
| eslint / prettier / tsc | ✅ limpio |
| `npm run build` | ✅ widget, `assets/widget-embed.js` (51 KB gzip) y `.css`, y panel |
| Smoke E2E real (uvicorn + HTTP/WS) | ✅ 19/19 (13 previos + 6 nuevos) |

**Smoke nuevo**:
- (14) canal WhatsApp por API, sin secretos en la respuesta; challenge de Meta 200 y token falso 403;
- (15) mensaje de WhatsApp firmado → bot → respuestas salientes en orden por la Graph API simulada;
- (16) acuse de lectura de Meta → entregas `read` (monótono);
- (17) ventana de 24 h (error 131047 de Meta) → `blocked_window` + nota interna;
- (18) widget publicado: configuración pública con ETag y CORS; iframe con CSP `frame-ancestors`;
- (19) sesión con clave: origen ajeno → 403; `identify` actualiza el cliente.

**BT-SMOKE** (`scripts/bt_smoke.py`) gana 4 chequeos para la puerta de Build & Test: `/embed.js` en el origen del widget, alta y publicación de un widget, configuración pública (sin orígenes, ETag → 304) y el frame servido por el proxy del widget con **una sola** CSP que contiene `frame-ancestors`. Se ejecutan en Build & Test.

## Archivos (rutas relativas a `wuala-support/`)
**Creados (47)**

| Área | Archivos |
|---|---|
| Omnicanal (18) | `backend/apps/omnichannel/`: `__init__`, `apps`, `models`, `admin`, `ingest`, `inbound`, `outbound`, `tasks`, `services`, `api_v1`, `migrations/0001_initial` (+ `__init__`) y `adapters/`: `__init__`, `base`, `graph`, `whatsapp`, `messenger`, `mock` |
| Widgets (12) | `backend/apps/widgets/`: `__init__`, `apps`, `models`, `schema`, `services`, `api_v1`, `views`, `admin`, `migrations/0001_initial` (+ `__init__`), `templates/widgets/frame.html` y `not_found.html` |
| Conversaciones (1) | `backend/apps/conversations/migrations/0002_conversation_channel.py` |
| Tests backend (6) | `test_omnichannel_adapters` (17), `test_omnichannel_inbound` (17), `test_omnichannel_outbound` (20), `test_conversations_u2` (9), `test_widgets_schema` (28) y `test_widgets_api` (19) |
| Widget (10) | `apps/widget/public/embed.js`, `src/embedBridge.ts`, `src/theme.ts`, `src/EmbedApp.tsx`, `src/embed-main.tsx`, `vite.embed.config.ts` y los tests `embedBridge.test.ts`, `theme.test.ts`, `embed.test.ts` y `embed.size.test.ts` |

**Modificados (27), todos aditivos**

| Área | Archivos |
|---|---|
| Configuración | `backend/config/settings.py`, `settings_test.py`, `urls.py`, `urls_v1.py` |
| Conversaciones | `backend/apps/conversations/models.py`, `services.py`, `serializers.py`, `views.py`, `urls.py` |
| Conocimiento | `backend/apps/knowledge/engine.py` |
| Widget | `apps/widget/src/session.ts`, `Chat.tsx`, `App.tsx`, `styles.css`, `vite.config.ts`, `package.json` y `nginx.conf` |
| Calidad | `vitest.config.ts`, `eslint.config.mjs`, `infra/ci/architecture-gate.sh`, `scripts/coverage_gate.py`, `scripts/smoke_e2e.py` y `scripts/bt_smoke.py` |
| Documentación y entorno | `README.md`, `.env.example`, `.env.local.example` y `liquidador/CLAUDE.md` |

**Compatibilidad (P10)**:
- Protocolo WS: solo se añadió el evento `delivery.updated` para staff.
- API legada: `POST /api/widget/session/` acepta `widget_key` y `host_origin` **opcionales**; sin ellos se comporta igual que antes. Se agregó `PATCH /api/widget/customer/`.
- Widget sin clave (`:5173/`): sin cambios visibles. Los 336 tests previos siguen verdes.
- Textos del bot: iguales. El estado `start` ahora saluda solo cuando una conversación se abre sin mensaje (los canales de Meta).
- Migraciones: solo aditivas (`Conversation.channel` es nullable y `external_thread_id` tiene default `""`).
- `open_conversation` y `post_customer_message` ganaron parámetros opcionales.

## Cumplimiento por regla
| Extensión / regla | Estado | Evidencia |
|---|---|---|
| **Security Baseline** | | |
| SECURITY-03 (logs sin secretos) | ✅ compliant | los secretos de Meta viven solo en variables de entorno; la API y el admin muestran la **presencia** de la variable, nunca su valor. `config` rechaza claves con token/secret/password |
| SECURITY-04 (cabeceras) | ✅ compliant | el frame lleva CSP con nonce y `frame-ancestors` exacto, más `Cache-Control: no-store`. nginx no agrega una segunda CSP (se verifica en BT-SMOKE) |
| SECURITY-05 (validación de entrada) | ✅ compliant | `read_body` con límite (413), sobre JSON (400), `validate_config` por campo, contraste WCAG AA, orígenes normalizados y nombres de variable con regex |
| SECURITY-08 (authn/authz) | ✅ compliant | webhook con `X-Hub-Signature-256` (`compare_digest`), challenge contra todos los canales; gestión solo para supervisores; la sesión con clave exige `Origin` = widget y `host_origin` publicado (403) |
| SECURITY-09/15 (errores sin filtrar) | ✅ compliant | envelope v1; frame inexistente → 404 genérico con `frame-ancestors 'none'` |
| SECURITY-11 (rate limit / contrapresión) | ✅ compliant | límite de pendientes con histéresis → 503 + `Retry-After`; `RATE_META` por proveedor |
| SECURITY-12 (secretos) | ✅ compliant | sin literales; `CHANNELS_MOCK_TRANSPORT` prohibido fuera de local (el backend no arranca) |
| SECURITY-01/02/06/07/14 infra | N/A | checklist de infraestructura del README (sin cambios en U2) |
| **Django REST** | | |
| Api (solo `/api/v1`) | ✅ compliant | 10 rutas nuevas con cursor, envelope y OpenAPI validado |
| Sec (DJ-SEC-01/02/03/04/07) | ✅ compliant | AGATE; `IsSupervisor` en la gestión; la configuración pública es de solo lectura |
| Async (DJ-ASYNC-02/04/05) | ✅ compliant | AGATE-17 (4 tareas nuevas enrutadas); cuerpos con `run_resilient`; encolado con `safe_delay` |
| Model (DJ-MODEL-02) | ✅ compliant | restricciones únicas condicionales (`external_id` del canal y de la entrega), único `(channel, external_id)` en la entrada, índices `chin_status_idx` y `conv_thread_idx`. Sin `default=[]/{}` |
| **Async Integration** | | |
| A/B (encolado y colas) | ✅ compliant | entrada → cola `ingest`; envío → `integrations`; requeue (60 s) y purga (diaria) en beat |
| C (AIN-RES-01/02/03) | ✅ compliant | bandeja `skip_locked`; lock por hilo (`chthread:`) y por conversación (`chsend:`); estados terminales `failed`/`blocked_window` con alerta o nota |
| D (backpressure) | ✅ compliant | 503 con histéresis (`source="channels"`); bulkhead `BULKHEAD_META` |
| **Integrations** | | |
| A INT-WHK (firma, idempotencia, tolerancia) | ✅ compliant | HMAC de Meta, deduplicación por `(canal, id externo)` con `ignore_conflicts`, eventos desconocidos ignorados (200) |
| B INT-OUT-01/02/03 | ✅ compliant | AGATE incluye `adapters/graph.py`: `guarded_call` (rate + breaker + bulkhead), `timeout=` explícito, 5 reintentos con jitter solo en transitorios; los errores permanentes no se reintentan |
| C (contratos y documentación) | ✅ compliant | OpenAPI validado; README «Omnicanal y widget instalable» con snippet, Meta, variables y reglas operativas |
| **Frontend** | | |
| B (calidad) | ✅ compliant | Vitest 78; 100 % de ramas en `theme.ts` y `embedBridge.ts` (FE-QA-06 en AGATE); eslint, prettier y tsc limpios |
| C (seguridad y rendimiento) | ✅ compliant | `embed.js` < 5 KB (test), shadow root cerrado, iframe diferido con `sandbox`, `postMessage` validando origin **y** source, `innerHTML` solo con trazos SVG constantes de una lista blanca (el ícono configurado elige la clave, nunca aporta marcado) |
| **PBT parcial** | | |
| PBT-02 (ida y vuelta) | ✅ compliant | `split_text`: unir las partes devuelve el texto y cada parte respeta el límite |
| PBT-03 (invariantes) | ✅ compliant | `layout` respeta los límites de cada canal; `next_status` monótono con estados terminales absorbentes; `contrast_ratio` simétrico en [1, 21]; `on_color` elige el mejor contraste; orígenes exactos y comodín (Hypothesis y fast-check en `embedBridge`) |
| PBT-07/08/09 | ✅ compliant | generadores de dominio (hosts, colores hex, eventos de estado); semillas por defecto de Hypothesis y fast-check, reproducibles con su salida. La firma de Meta (válida, mutada, ausente) y `public_view` sin orígenes se cubren con tests de ejemplo |
| **Mandatos** | | |
| CONSEQ | ✅ | ver la sección siguiente |
| BT-SMOKE | ⏳ | corresponde a la puerta de Build & Test de U2 (chequeos ya agregados) |

## CONSEQ vigentes en esta puerta
- **Credenciales en variables de entorno**: no podrás cambiar un token de Meta sin reiniciar backend y worker con la variable nueva.
- **Sin plantillas de WhatsApp**: no podrás escribirle a un cliente pasadas 24 h desde su último mensaje hasta que él vuelva a escribir. La entrega queda `blocked_window` y el agente ve una nota interna.
- **Iframe servido desde el origen del widget**: no podrás publicar el widget sin que nginx (o el proxy de Vite) reenvíe `/embed/frame/` y `/api/` al backend. Ya lo hacen compose y dev.
- **Sin descarga de adjuntos**: no podrás ver en el panel la foto o el audio del cliente, solo el aviso con su tipo e id.
- **Identidad no firmada**: no podrás confiar en el nombre o el email que pase la página. Se muestran como no verificados.
- **Borrado de canales**: no podrás borrar un canal que tenga entradas, entregas o widget (PROTECT). Se desactiva con `is_active`. Las conversaciones solo conservan la referencia (SET_NULL).
- **Graph API simulada**: el smoke y los tests usan `CHANNELS_MOCK_TRANSPORT`. No podrás afirmar la compatibilidad con Meta real sin una prueba con un número y una página de prueba de Meta (fuera del repositorio).

## Ajustes y desviaciones (para revisión)
1. **Origen del iframe** (ajuste 1 del plan): el frame se sirve desde el origen del widget. nginx y el proxy de Vite reenvían `/embed/frame/` al backend, que genera la página con la CSP. `embed.js` vive en `apps/widget/public/`, no en el static del backend.
2. **Sesión con clave** (ajuste 2): exige `Origin` = `WIDGET_PUBLIC_URL` (en local también `CORS_ALLOWED_ORIGINS`) y que `host_origin` esté entre los orígenes publicados.
3. **Transporte simulado** (ajuste 3): `CHANNELS_MOCK_TRANSPORT` simula la Graph API con reglas por destinatario. Está prohibido en producción.
4. **Protocolo página ↔ iframe**: se agrega `close` en la dirección de la página al iframe. No se emite `resize`, porque el panel tiene tamaño fijo.
5. **Configuración inicial del frame**: incluye los orígenes (ya son públicos vía `frame-ancestors`) para que el iframe valide a su padre.
6. **Bot en canales de Meta**: el estado `start` ahora saluda (`_on_start`), porque la conversación se abre con el primer mensaje del cliente y no con el formulario del widget.
7. **API extra**: `GET /api/v1/conversations/{id}/deliveries` y el campo `external_id` en las entregas, para que U3 muestre el estado por mensaje.
8. **Claves de almacenamiento**: el lanzador usa `ws:<clave>:open` y el iframe `ws:<clave>:session`, así cada widget tiene su sesión.
9. **Reintentos de procesamiento**: la base y el tope viven en la configuración (`CHANNELS_PROCESS_*`) para que los tests corran con 0.

## Limitaciones conocidas
- La consola (U3) aún no tiene pantallas para canales y widgets: se gestionan por la API v1, Swagger y el admin. El editor visual con vista previa queda en U3 (`CONSOLE_ORIGIN` ya se incluye en `frame-ancestors` para la vista previa).
- El esquema estrella, la caché de lectura y los diagramas siguen en U4.
