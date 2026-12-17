# Mapa de requisitos a unidades: Amendment 1

User Stories se omitió (plan aprobado), así que el mapa usa los requisitos FR, SEC y NFR. "Dueña" es la unidad que entrega el requisito y lo verifica. "Apoya" son las unidades que lo consumen o completan su parte visible.

| Requisito | Dueña | Apoya | Verificación principal |
|---|---|---|---|
| FR-01 Tokens de integración | U1 | U3 (pantalla) | pytest tokens/auth; smoke |
| FR-02 Webhook de entrada | U1 | U2 (`channel.message`) | pytest ingest; smoke firmado y replay |
| FR-03 Validación por contrato | U1 | U3 (catálogo, editor, probador) | pytest motor y API; smoke valid/invalid |
| FR-04 Callbacks salientes | U1 | – | pytest SSRF y reintentos (transporte simulado) |
| FR-05 Backoff y bulkhead | U1 | U2 (proveedor `meta`) | PBT full jitter; pytest bulkhead |
| FR-06 Alertas | U1 | U3 (centro de alertas) | pytest deduplicación; smoke WS `alert` |
| FR-07 Adaptadores de canal | U2 | U3 (pantalla de canales) | pytest adaptadores; smoke WhatsApp simulado |
| FR-08 Widget instalable y editable | U2 | U3 (editor visual) | pytest CSP/ETag/origen; Vitest embed; smoke |
| FR-09 Consola principal | U3 | U4 (series) | Vitest y Testing Library; BT-SMOKE de rutas |
| FR-10 Esquema estrella | U4 | – | pytest ETL y PBT del agregado; CI Postgres |
| FR-11 Caché | U4 | U1 (catálogo), U2 (configuración del widget) | pytest anti-estampida y ETag |
| FR-12 Documentación | U4 | U1 (`/api/docs/` base) | schema válido; documentos entregados |
| SEC-A1-01 Tokens con hash y enmascarados | U1 | – | pytest; grep de logs |
| SEC-A1-02 Webhook (auth, scope, tamaño, rate, replay) | U1 | – | pytest y smoke |
| SEC-A1-03 SSRF | U1 | – | pytest |
| SEC-A1-04 Firma Meta | U2 | – | pytest |
| SEC-A1-05 Iframe y postMessage | U2 | U3 (vista previa) | pytest y Vitest |
| SEC-A1-06 Gestión solo para supervisores | U1 | U2, U3 | pytest de permisos |
| SEC-A1-07 Auditoría de gestión | U1 | U2 | pytest (ConversationEvent/log) |
| NFR-A1-01 p95 < 200 ms en lecturas cacheadas | U4 | U2 | medición en tests de la API |
| NFR-A1-02 Ingesta < 50 ms | U1 | – | test con presupuesto; AGATE sin I/O |
| NFR-A1-03 500 WS por proceso | U1 | U3 | diseño de consumers; sin estado por conexión |
| NFR-A1-04 Full jitter | U1 | – | PBT |
| NFR-A1-05 Bulkhead y breaker | U1 | U2 | pytest |
| NFR-A1-06 Load shedding | U1 | – | pytest y smoke |
| NFR-A1-07 Caché anti-estampida | U4 | – | pytest |
| NFR-A1-08 Memoria (lotes, `only`, cursor, slots) | U4 | U1, U2 | pytest ETL con N > lote; revisión |
| NFR-A1-09 Complejidad (O(1) dedupe, O(Δ) ETL, sin N+1) | U1 | U4 | `django_assert_num_queries` |
| NFR-A1-10 Bundle ≤ 250 KB y code-splitting | U3 | – | medición en el build |
| NFR-A1-11 Clean code e inyección de dependencias | todas | – | revisión y lint |

## Componentes por unidad (cada uno tiene exactamente una dueña)

| Unidad | Componentes dueños |
|---|---|
| U1 | C-02, C-03, C-04, C-05, C-06, C-11; C-01 (URLs v1, colas, spectacular) |
| U2 | C-07, C-08, C-10, C-13, C-14; C-12 (protocolo embed y tipos) |
| U3 | C-15; C-12 (cliente v1) |
| U4 | C-09; C-01 (`config/cache.py`, beat del ETL) |

Validación:
- [x] Los 12 FR, 7 SEC y 11 NFR tienen unidad dueña.
- [x] Los componentes C-01..C-15 están asignados. C-01 y C-12 se reparten por partes disjuntas.
- [x] No hay requisito cuya dueña dependa de una unidad posterior.
