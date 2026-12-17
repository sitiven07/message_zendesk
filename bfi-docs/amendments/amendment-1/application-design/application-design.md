# Application Design: Amendment 1 (consolidado)

**Decisiones**: Q1 a Q9 = A (recomendadas), en `../application-design-plan.md`.
**Detalle**: [components.md](components.md) · [component-methods.md](component-methods.md) · [services.md](services.md) · [component-dependency.md](component-dependency.md)

## 1. Decisiones de diseño

| Id | Decisión |
|---|---|
| AD-01 | Una app Django por dominio: `contracts`, `alerts`, `omnichannel`, `widgets` y `analytics`. `integrations` se amplía con tokens, ingesta y callbacks. La fachada de cada app es `services.py`. |
| AD-02 | Comunicación por llamadas directas a fachadas, en un solo sentido. Las dependencias que irían hacia arriba se invierten con hooks registrados en `AppConfig.ready()`. |
| AD-03 | Django sirve `/embed.js` y `/embed/frame/<key>/` con `frame-ancestors` por clave. Los assets del widget vienen de `WIDGET_ASSET_BASE`. |
| AD-04 | La consola usa `react-router-dom` v6 y `@tanstack/react-query` v5. |
| AD-05 | Estilo con tokens CSS, CSS Modules y un kit propio de UI, sin framework CSS. Tema oscuro neón/glass. |
| AD-06 | Gráficas SVG propias (sparkline, área, barras y KPI). |
| AD-07 | Listas virtualizadas con el hook propio `useVirtualList`, de altura fija. |
| AD-08 | La tarea `process_inbound` despacha por `type` con un registro de handlers. El callback va en una tarea separada. |
| AD-09 | Colas Celery: `ingest`, `callbacks` y `analytics`. Las tareas actuales siguen en `default`. |
| AD-10 | Resueltas por el contexto: app `omnichannel` (evita el choque con django-channels), API `/api/v1/`, rol de gestión `is_staff` o `is_supervisor`, DSL de `rules.py` en los contratos e iconos de `lucide-react`. |
| AD-11 | Entrada de contratos validada con `jsonschema` (Draft 2020-12): es una librería probada; un validador propio de JSON Schema sería código frágil. Nueva dependencia vía `requirements.in`. |
| AD-12 | Documentación OpenAPI con `drf-spectacular` (A1-D13). Nueva dependencia. |

## 2. Componentes (resumen)

| Id | Componente | Unidad |
|---|---|---|
| C-01 | `config` (URLs v1, colas, beat, `config/cache.py`) | U1, U4 |
| C-02 | `conversations.realtime` y `conversations.dispatch` (hooks `on_broker_down`, colas) | U1 |
| C-03 | `integrations.resilience` (full jitter, `Bulkhead`, hook `on_breaker_open`) | U1 |
| C-04 | `integrations` (tokens, auth, signing, ingest, handlers, callbacks) | U1 |
| C-05 | `contracts` (Contract, ContractValidation, ContractEngine) | U1 |
| C-06 | `alerts` (Alert, raise/ack/resolve, WS y Slack) | U1 |
| C-07 | `omnichannel` (Channel, adaptadores web/WhatsApp/Messenger, registro) | U2 |
| C-08 | `widgets` (WidgetConfig, embed.js, frame, configuración pública) | U2 |
| C-09 | `analytics` (dimensiones, hechos, ETL, KPIs y series) | U4 |
| C-10 | `conversations` (canal, thread, hook de salida) | U2 |
| C-11 | `accounts/permissions.py` (permisión de supervisor reutilizable) | U1 |
| C-12 | `support-sdk` (cliente v1, protocolo embed, tipos) | U2, U3 |
| C-13 | `apps/widget` (modo embebido y de vista previa) | U2 |
| C-14 | `embed.js` | U2 |
| C-15 | Consola (`apps/agent-desk`) | U3 |

## 3. Trazabilidad de requisitos

| Requisito | Componentes |
|---|---|
| FR-01 tokens | C-04 (tokens, auth), C-11 |
| FR-02 webhook | C-04 (ingest, signing, handlers), C-02 (colas) |
| FR-03 contratos | C-05, C-04 (handlers), C-03 |
| FR-04 callbacks | C-04 (callbacks), C-03 |
| FR-05 backoff y bulkhead | C-03 |
| FR-06 alertas | C-06, C-02, C-03 (hooks) |
| FR-07 adaptadores | C-07, C-10, C-04 (InboundRequest) |
| FR-08 widget | C-08, C-13, C-14, C-12 |
| FR-09 consola | C-15, C-12 |
| FR-10 esquema estrella | C-09 |
| FR-11 caché | C-01 (`config/cache.py`), C-08, C-05, C-09 |
| FR-12 documentación | C-01 (drf-spectacular) y `docs/` en U4 |
| SEC-A1-01..07 | C-04, C-07, C-08, C-11 y auditoría en cada fachada |
| NFR-A1-01..11 | S-1 (shedding, ingesta sin I/O), C-03, C-01, C-09, C-15 |

## 4. Validación de consistencia

- [x] Cada FR, SEC y NFR tiene al menos un componente responsable.
- [x] No hay ciclos de importación a nivel de módulo. Los dos casos con riesgo de ciclo se resuelven así:
  - `dispatch` ↔ `alerts`: hook.
  - `integrations.handlers` ↔ `contracts`: import diferido.
- [x] P10: solo hay elementos aditivos (campos nullable, rutas nuevas, eventos WS nuevos y parámetros opcionales).
- [x] Convenciones del gate respetadas: escrituras de conversación por `services.py`, `safe_delay` y `run_resilient`, y `timeout=` en los clientes nuevos (callbacks, Meta, Slack).
- [x] Todo componente es inyectable para tests (`client`, `clock`, `cache`, `resolver`, `rand`).

## 5. Riesgos de diseño y mitigación

| Riesgo | Mitigación |
|---|---|
| El bulkhead en caché deja cupos colgados si un worker muere | TTL de seguridad por cupo (60 s) y liberación en `__exit__` |
| Anti-replay dependiente de la caché (LocMem en local no se comparte entre procesos) | En producción, Redis. En local, un solo proceso. Se documenta: **CONSEQ**, sin Redis no podrás garantizar el anti-replay entre varios workers |
| SSRF por DNS rebinding | Se resuelve el DNS una vez y se conecta a la IP validada, conservando la cabecera `Host` |
| Un ETL largo bloquea otros procesos | Cola `analytics` aislada, lote acotado y lock global con TTL |
| Bundle de la consola por encima del presupuesto | Rutas diferidas, iconos importados uno a uno y gráficas propias. Se medirá en Build and Test |
