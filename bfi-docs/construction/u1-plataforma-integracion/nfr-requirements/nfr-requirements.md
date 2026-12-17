# Requisitos NFR: amendment-1 (fijados en U1, heredados por U2 a U4)

**Decisiones**: NFR-U1 Q1..Q4 = A.
**Vigentes del hardening**: NFR-S1..S14, NFR-A1..A4, NFR-P1..P3 y NFR-M1..M4 (`construction/wuala-support-hardening/nfr-requirements/`). Este documento los amplía y no relaja ninguno.

## 1. Rendimiento

| Id | Requisito | Valor | Cómo se verifica |
|---|---|---|---|
| NFR-R1 | Latencia de ingesta del webhook | p95 < 50 ms, p50 < 20 ms (servidor local, SQLite, sin red) | Smoke: 200 webhooks firmados en secuencia; falla si p95 ≥ 50 ms (Q1) |
| NFR-R2 | Ingesta sin I/O externo | 0 llamadas HTTP en la petición | pytest: el transporte httpx de prueba lanza una excepción si se usa |
| NFR-R3 | Consultas por ingesta | ≤ 6 (token, integración, conteo de pendientes cacheado, idempotencia, insert, `last_used_at` como máximo una vez por minuto) | `django_assert_max_num_queries(6)` |
| NFR-R4 | Lecturas cacheadas (catálogo de contratos, configuración y KPIs) | p95 < 200 ms | U1: catálogo con `cached()`; U4: medición en el smoke |
| NFR-R5 | Validación de contrato desde la API | presupuesto de 5 s; más allá, 202 asíncrono | pytest con reloj y transporte lento simulados |
| NFR-R6 | Verificación de token | O(1): búsqueda por prefijo único indexado y una comparación en tiempo constante | revisión y test de consultas |
| NFR-R7 | Deduplicación y anti-replay | O(1) por clave de caché (`cache.add`) | revisión y PBT |
| NFR-R8 | Sin N+1 en los listados v1 | `select_related`/`only()`; paginación por cursor (tamaño 50, máximo 200) | `django_assert_max_num_queries` por listado |
| NFR-R9 | WS | 500 conexiones por proceso: el evento `alert` es un único `group_send` y los consumers no guardan estado nuevo por conexión | diseño y revisión |

## 2. Disponibilidad y resiliencia

| Id | Requisito | Valor (configurable por entorno) |
|---|---|---|
| NFR-D1 | Límites por proveedor (Q2) | **wuala**: bulkhead 10, rate 20/s · **callbacks**: bulkhead 20 global y 4 por integración · **slack**: bulkhead 2, rate 1/s · **meta** (U2): bulkhead 10, rate 20/s |
| NFR-D2 | Circuit breaker | el actual (5 fallos → open, 30 s → half-open, una sola sonda) para wuala, meta, slack y anthropic. Los callbacks usan un breaker **por integración**, para que un destino caído no afecte a los demás |
| NFR-D3 | Backoff | full jitter `U(0, min(cap, base·2^n))`. Procesamiento: 3 intentos, base 1 s, tope 30 s. Callbacks: 5 intentos, base 2 s, tope 60 s. Lecturas: 2 reintentos, base 0,5 s, tope 5 s. Se respeta `Retry-After` (tope 60 s) |
| NFR-D4 | Load shedding | más de 1000 pendientes → 503 + `Retry-After: 30`; se resuelve por debajo del 80 % |
| NFR-D5 | Sin pérdida de pedidos | todo pedido aceptado (202) termina en `done` o `failed`. Si el broker o un worker cae, el barrido reencola cada 60 s (`accepted` > 60 s y `processing` > 5 min) |
| NFR-D6 | Efecto una sola vez | idempotencia por `(integration, key)`; ejecución por `idempotency_key` único; `select_for_update(skip_locked)` en el procesamiento |
| NFR-D7 | Aislamiento por colas | `ingest`, `callbacks`, `analytics` y `default` separadas; un destino lento solo ocupa la cola `callbacks` |
| NFR-D8 | Bulkhead sin fugas | cada cupo tiene un TTL de 60 s y se libera en `__exit__` aunque haya excepción |

## 3. Seguridad (SEC-A1 y extensiones nuevas)

| Id | Requisito | Valor |
|---|---|---|
| NFR-S15 | Secretos de token | solo SHA-256 del secreto (32 bytes de entropía); comparación con `hmac.compare_digest`; el texto plano solo vive en la respuesta de emisión |
| NFR-S16 | Secreto de firma en reposo | Fernet (AES-128-CBC + HMAC-SHA256) con `FIELD_ENCRYPTION_KEY`. Fuera de local es obligatoria: sin ella, `ImproperlyConfigured` |
| NFR-S17 | HMAC del webhook (INT-WHK-01) | `sha256`, ventana de ±300 s, nonce con TTL de 600 s; verificación en tiempo constante |
| NFR-S18 | Idempotencia de entrada (INT-WHK-02) | clave obligatoria, única por integración |
| NFR-S19 | Respuesta rápida + asíncrono (INT-WHK-03) | 202 sin I/O externo (NFR-R1/R2) |
| NFR-S20 | Validación tolerante (INT-WHK-04) | claves extra ignoradas; tipos y tamaños acotados (`data` ≤ 64 KB, textos ≤ 2000, `kind` ≤ 40) |
| NFR-S21 | Auditoría del evento (INT-WHK-05) | `InboundRequest` guarda metadatos para siempre y payload 30 días; log `audit` de la gestión |
| NFR-S22 | SSRF | BR-CB-01: https en producción, IP pública validada, sin redirecciones, timeout de 5 s, respuesta ≤ 64 KB |
| NFR-S23 | Autorización v1 | tokens de integración solo en `/hooks/*` y `/contracts/*/validate|execute`; JWT de agente en el resto; gestión solo para supervisores. Por defecto todo se niega (`DEFAULT_PERMISSION_CLASSES` sigue en IsAuthenticated) |
| NFR-S24 | Rate limit de la API v1 | por token 120/min (ingesta); por agente, el throttle `user` existente |
| NFR-S25 | Logs | el filtro de enmascarado se amplía a `wst_*` (deja solo el prefijo), `X-WS-Signature`, `signing_secret` y `Authorization`; nunca se registra el payload completo |
| NFR-S26 | Errores v1 (DJ-API) | envelope `{"error":{"code","message","details?"}}` y catálogo cerrado (BR, catálogo de errores); 500 genérico sin traza |
| NFR-S27 | Documentación de la API | `/api/schema/` y `/api/docs/`: públicos en local; en producción solo para usuarios staff |

## 4. Mantenibilidad

| Id | Requisito | Valor |
|---|---|---|
| NFR-M5 | Cobertura de ramas bloqueante (Q3) | ≥ 90 % en `integrations/{tokens,auth,signing,ingest,handlers}.py`, `contracts/*` y `alerts/*`. ≥ 95 % en `tokens.py`, `signing.py`, `auth.py` y `callbacks.py`. Se aplica con `coverage report --fail-under` por archivo (script `scripts/coverage_gate.py`) |
| NFR-M6 | PBT (PBT-02/03/07/08/09) | `sign`/`verify` en ida y vuelta (cualquier cuerpo y timestamp en la ventana valida; cualquier mutación de un byte falla); `full_jitter` siempre en `[0, min(cap, base·2^n)]`; deduplicación de alertas (N repeticiones → 1 alerta con `count = N`); `mask()` nunca contiene el secreto |
| NFR-M7 | API v1 (DJ-API) | una vista por recurso y verbo; serializadores explícitos (`fields` enumerados, sin `__all__`); paginación por cursor; versionado por URL `/api/v1/` |
| NFR-M8 | Async (AIN A, B, D) | la vista solo encola tras el commit (A); el worker llama a la fachada de servicios, nunca a la vista (B); `InboundRequest` y `ContractValidation` permiten auditar y reprocesar (comando `reprocess_inbound <id>`, solo para `failed`) (D) |
| NFR-M9 | Calidad | ruff, ruff format, sin `# noqa` nuevos salvo justificados; constructores con inyección (`client`, `clock`, `cache`, `resolver`, `rand`) |

## 5. Observabilidad (Q4)

| Id | Requisito | Valor |
|---|---|---|
| NFR-O1 | Logs estructurados | JSON con `request_id`, `integration_id`, `inbound_request_id`, `stage` (`accept`, `process`, `callback`), `duration_ms` y `outcome` |
| NFR-O2 | Métricas internas | contadores por minuto en caché (ventanas de 60 min): `ingest.accepted`, `ingest.rejected.<code>`, `ingest.processed`, `ingest.failed`, `callback.delivered`, `callback.exhausted`, `contract.<status>`; latencia de ingesta en un histograma de buckets fijos (5/10/20/50/100/250/500 ms) para calcular p50/p95 en O(1) de memoria |
| NFR-O3 | Endpoint | `GET /api/v1/ops/metrics` (agentes autenticados) con los contadores y percentiles; lo consumirá U3 |
| NFR-O4 | Alertas | catálogo BR-AL-01; Slack opcional |
| NFR-O5 | Fuera de alcance | Prometheus/OpenTelemetry. **CONSEQ**: no podrás conectar Grafana ni un APM sin añadir `prometheus-client` u OpenTelemetry. Las métricas en caché se pierden al reiniciar Redis (son operativas, no históricas; lo histórico llega con U4) |

## 6. Consecuencias (CONSEQ)

- **NFR-R1**: el p95 se mide en local, en secuencia y con SQLite. No podrás afirmar ese p95 bajo concurrencia real ni con Postgres sin una prueba de carga (fuera de alcance por A1-D11).
- **NFR-D1/D4**: sin Redis compartido, el bulkhead, el rate limit y el nonce valen por proceso. No podrás garantizar los límites globales con varios workers sin Redis (en producción ya está en compose).
- **NFR-S16**: sin `FIELD_ENCRYPTION_KEY` estable, no podrás descifrar los secretos de firma existentes al rotar `SECRET_KEY`. Debe gestionarse como un secreto independiente.
