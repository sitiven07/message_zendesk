# Unidades de trabajo: Amendment 1

**Decisiones**: UG-Q1 = A, UG-Q2 = A, UG-Q3 = A (`../unit-of-work-plan.md`).
- Las pantallas de gestión se construyen todas en U3.
- `main` queda siempre verde: lo que necesita credenciales externas queda apagado hasta configurarlas.
- En U3, los KPIs vienen de una `MetricsSource` intercambiable.

Ciclo de cada unidad: Functional Design → (solo U1: NFR Requirements y NFR Design) → plan de Code Generation → generación → Build and Test (pytest, Vitest, lint, typecheck, AGATE, smoke ampliado y BT-SMOKE) → commit y push → puerta.

---

## U1. Plataforma de integración
**Objetivo**: que cualquier sistema externo (Slack, Wuala o una herramienta) pida trabajo con un token Bearer y que wuala-support valide contra contratos antes de actuar sobre Wuala, de forma resiliente y con alertas.

**Componentes**:
- C-01 parcial: URLs v1, colas, settings y drf-spectacular base.
- C-02 y C-03: hooks, colas, full jitter, `Bulkhead` y `on_breaker_open`.
- C-04 completo.
- C-05 completo.
- C-06 completo.
- C-11.

**Alcance**:
- Modelos y migraciones: `Integration`, `IntegrationToken`, `InboundRequest`, `Contract`, `ContractValidation` y `Alert`.
- API v1:
  - `/hooks/inbound/` y `/hooks/requests/{id}/`.
  - `/integrations/` y sus tokens.
  - `/contracts/`, con `validate` y `execute`.
  - `/alerts/`, con `ack` y `resolve`.
- Tareas: `process_inbound` (`ingest`), `deliver_callback` y `send_slack` (`callbacks`).
- Seed de contratos: `order.cancel` y `order.change_slot`. El mock de Wuala se extiende si hace falta, solo con lecturas.
- Admin de Django para integraciones, tokens (sin mostrar el hash), contratos, validaciones y alertas.
- Swagger UI en `/api/docs/` con los endpoints de U1.

**Fuera de U1**: pantallas de la consola (U3).

**Criterios de salida**:
- Tests de tokens (emitir, verificar, revocar, rotar, vencer y scopes).
- Tests de firma y anti-replay, más PBT de `sign`/`verify` y `full_jitter`.
- Idempotencia del webhook.
- Load shedding con 503 y `Retry-After`.
- Contratos `valid`, `invalid` y `error`, con presupuesto de 5 s.
- `execute`, con y sin aprobación.
- SSRF bloqueado.
- Deduplicación de alertas, difusión por WS y Slack apagado sin URL.
- Smoke: token → webhook firmado → resultado por GET; replay rechazado; alerta recibida por WS de agente.
- AGATE con checks nuevos: imports entre apps solo por fachada y vistas de ingesta sin I/O externo.

## U2. Omnicanal e iframe instalable
**Objetivo**: atender desde WhatsApp, Messenger y cualquier web con el mismo bot y los mismos agentes, e instalar el chat con una línea.

**Componentes**: C-07, C-08, C-10, C-12 (protocolo embed y tipos), C-13 y C-14.

**Alcance**:
- Modelos y migraciones: `Channel` y `WidgetConfig`; en `Conversation`, los campos aditivos `channel` y `external_thread_id`.
- Adaptadores `web`, `whatsapp` y `messenger`, probados con transporte simulado. Los de Meta se activan solo con variables de entorno.
- Webhooks `/api/v1/channels/{kind}/webhook/` (GET de verificación y POST firmado), más el hook de salida en `conversations`.
- Widget: `/embed.js`, `/embed/frame/{key}/` con `frame-ancestors`, `/api/v1/widget/{key}/config` con `ETag`, y CRUD y publicación por API y admin.
- `apps/widget` en modo embebido y modo de vista previa.

**Fuera de U2**: el editor visual y las pantallas de canales (U3).

**Criterios de salida**:
- Firma Meta válida e inválida y challenge.
- Parseo de texto y de respuestas a botones.
- Mensaje duplicado ignorado.
- Una respuesta del bot sale por el adaptador.
- Las opciones se convierten a botones, lista o texto numerado.
- Saneo del tema.
- `frame-ancestors` por clave y origen no permitido con 403.
- `ETag` con 304.
- Vitest del protocolo embed (validación de origen) y de `embed.js` en jsdom.
- Smoke: `embed.js` 200, frame con su CSP, configuración con `ETag`, webhook simulado de WhatsApp que recibe respuesta del bot por el adaptador.
- Los 7 escenarios actuales del smoke siguen en verde (P10).

## U3. Consola futurista
**Objetivo**: un único panel principal, rápido y con iconos, que reúne atención, integraciones, contratos, canales, widget, alertas, conocimiento y métricas.

**Componentes**: C-15 completo y C-12 (cliente v1).

**Alcance**:
- Shell con navegación lateral (`lucide-react`), rutas diferidas y tema neón/glass con tokens CSS y modo de movimiento reducido.
- Kit `ui/`.
- Secciones:
  - Inicio, con `MetricsSource` (estadísticas actuales y conteos en vivo).
  - Conversaciones: migra el panel actual sin perder funciones y añade la lista virtualizada.
  - Integraciones y tokens: crear, mostrar una sola vez y copiar, revocar y rotar.
  - Contratos: catálogo, editor JSON validado y probador.
  - Canales.
  - Editor de widget: formulario, vista previa en vivo, publicar y copiar el snippet.
  - Alertas en tiempo real.
  - Conocimiento.
- `useRealtime` con los eventos `alert`, `metrics` y `queue.changed`.

**Criterios de salida**:
- Vitest con umbral de ramas en la lógica nueva (`useVirtualList`, `MetricsSource`, `api` de cada feature, store de alertas y validadores de formularios).
- Tests de comportamiento de los componentes clave con Testing Library.
- Bundle inicial ≤ 250 KB gzip, medido en el build.
- BT-SMOKE de cada ruta de la consola por el proxy, más el inicio de sesión.
- Las funciones del panel actual siguen disponibles (aceptar, transferir, resolver, notas y correcciones).

## U4. Datos, caché y documentación
**Objetivo**: métricas analíticas sin cargar la base transaccional, caché que soporta picos de lecturas simultáneas, y documentación y diagramas finales.

**Componentes**: C-09 y C-01 (`config/cache.py` y beat), más la documentación.

**Alcance**:
- Dimensiones y hechos, `EtlWatermark`, `run_etl` (cola `analytics`, beat cada 60 s) y `ensure_dates`.
- `/api/v1/analytics/kpis` y `/series`, cacheados.
- `cached()` aplicado a la configuración del widget, al catálogo de contratos y a la analítica, con invalidación por evento.
- La consola cambia `MetricsSource` a la analítica y añade las series (área y barras).
- Documentación en `bfi-docs/amendments/amendment-1/docs/`:
  - Guía de integración (curl, JS y Python).
  - Catálogo de contratos.
  - Diagramas Mermaid: acciones por caso de uso, WebSocket JS, agentes Python, arquitectura y modelo estrella.
- README y `CLAUDE.md` actualizados.

**Criterios de salida**:
- ETL idempotente: dos ejecuciones dan el mismo resultado.
- ETL reanudable desde la marca de agua.
- Memoria acotada por lote (prueba con N mayor que el lote).
- PBT del agregado: la suma de los hechos coincide con la consulta OLTP.
- `cached()` sin estampida: un solo cálculo con N peticiones concurrentes simuladas.
- `/api/docs/` válido (schema sin errores).
- CI `test:postgres` cubre los upserts en Postgres.
- Smoke: KPIs servidos desde el esquema estrella tras una conversación.
