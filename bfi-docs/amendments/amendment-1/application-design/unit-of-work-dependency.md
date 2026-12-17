# Dependencias entre unidades: Amendment 1

## Matriz (fila depende de columna)

| ↓ depende de → | Base actual (hardening) | U1 | U2 | U3 | U4 |
|---|---|---|---|---|---|
| **U1** Integración | ✔ conversations, dispatch, resilience, openapi, rules, Correction | – | | | |
| **U2** Omnicanal + iframe | ✔ conversations, motor del bot, widget actual | ✔ InboundRequest, `process_inbound`, Bulkhead, alertas | – | | |
| **U3** Consola | ✔ panel actual, SDK WS, API de estadísticas | ✔ API v1 de integraciones, contratos y alertas; evento WS `alert` | ✔ API v1 de canales y widget; vista previa del widget | – | |
| **U4** Datos + docs | ✔ modelos OLTP (lectura) | ✔ ContractValidation e Integration (lectura) | ✔ Channel (lectura) | ✔ `MetricsSource` (cambio de fuente) | – |

Orden obligatorio: **U1 → U2 → U3 → U4**. Ninguna unidad depende de una posterior, así que no hay ciclos.

## Contratos de integración entre unidades

| Proveedor → consumidor | Contrato | Estabilidad |
|---|---|---|
| U1 → U2 | Handler `channel.message` registrado con `handlers.register`; `InboundRequest` con clave = id externo del mensaje | Fijado en el Functional Design de U1 |
| U1 → U2 | `resilience.for_provider("meta")` → `(limiter, breaker, bulkhead)` | Fijado en el NFR Design de U1 |
| U1 → U3 | Rutas y esquemas de `/api/v1/integrations`, `/contracts` y `/alerts` (OpenAPI en `/api/schema/`) | Congelados al cerrar U1; cambios solo aditivos |
| U1 → U3 | Evento WS `alert` `{id, kind, severity, message, count, status, last_seen}` en `AGENTS_GROUP` | Congelado al cerrar U1 |
| U2 → U3 | `/api/v1/channels` y `/widgets`; `EmbedMsg` (`preview:config`) en `support-sdk` | Congelados al cerrar U2 |
| U3 → U4 | Interfaz `MetricsSource { kpis(): Promise<Kpis>; series?(m, b): Promise<SeriesPoint[]> }` | Fijada en el Functional Design de U3 |
| U1, U2 → U4 | Columnas leídas por el ETL: timestamps, estado, canal, agente, tema e integración | Solo lectura; el ETL tolera nulos |

## Recursos compartidos

| Recurso | Unidades | Regla |
|---|---|---|
| `conversations/services.py` | U1 (notas, apertura), U2 (canal, hook de salida) | Solo parámetros opcionales nuevos; firmas existentes intactas |
| `AGENTS_GROUP` (WS) | U1 (`alert`), U3 (consumo), U4 (`metrics`) | Eventos aditivos; el panel viejo ignora los eventos que no conoce |
| `config/settings.py` y `urls.py` | Todas | Un bloque por unidad, comentado |
| `infra/ci/architecture-gate.sh` | U1 (fachadas e ingesta), U2 (adaptadores con `timeout=`), U4 (ETL sin `.all()` sin lote) | Checks solo añadidos, nunca relajados |
| `scripts/smoke_e2e.py` | Todas | Escenarios añadidos; los 7 actuales no se tocan |
