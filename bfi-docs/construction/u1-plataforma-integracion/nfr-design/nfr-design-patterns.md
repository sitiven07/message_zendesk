# Patrones de diseño NFR: amendment-1 (fijados en U1)

**Decisiones**: NFRD-U1 Q1..Q4 = A.

## 1. Resiliencia

### P-RES-01 Bulkhead por cupos con nombre (Q1 = A, Q2 = A)
```python
class Bulkhead:
    def __init__(self, name, limit, *, ttl=60, cache=None): ...
    def __enter__(self):
        token = uuid4().hex
        for i in range(self.limit):                      # O(N), N ≤ 20
            if self.cache.add(f"bh:{self.name}:{i}", token, self.ttl):
                self.slot = (i, token); return self
        raise TransientError("bulkhead_full")            # falla rápido, sin esperar
    def __exit__(self, *exc):
        i, token = self.slot
        if self.cache.get(f"bh:{self.name}:{i}") == token:   # libera solo el cupo propio
            self.cache.delete(f"bh:{self.name}:{i}")
```
- Si el worker muere, el cupo caduca en 60 s. El TTL debe ser mayor que el timeout más largo del proveedor (15 s en Wuala, 5 s en callbacks).
- Los cupos se recorren desde un índice inicial aleatorio, para repartir y no chocar siempre en el cupo 0.
- En los callbacks se anidan dos bulkheads, el global (`callbacks`, 20) y el de la integración (`callbacks:<id>`, 4), y se toman en ese orden fijo para evitar interbloqueos.
- **Liberación**: la comparación y el borrado no son atómicos en la caché de Django. El efecto en el peor caso es liberar un cupo que ya había caducado y fue retomado, lo que deja un exceso de 1 durante una ventana mínima. Se acepta y queda documentado.

### P-RES-02 Circuit breaker por destino
- Se reusa el `CircuitBreaker` existente, con la clave `cb:<proveedor>` o `cb:callback:<integration_id>`.
- Al pasar a `open` llama a los hooks `on_breaker_open`; al volver a `closed`, a los hooks `on_breaker_close` (alertas, BR-AL-04).
- Orden de las protecciones en cada llamada saliente: **breaker** (corta sin consumir nada) → **rate limiter** → **bulkhead** → **HTTP con `timeout=`**.

### P-RES-03 Reintentos con full jitter
```python
def full_jitter(attempt, *, base, cap, rand=random.random) -> float:
    return rand() * min(cap, base * 2 ** attempt)
```
- Si hay `Retry-After`, se usa `max(full_jitter, min(retry_after, 60))`.
- Las tareas usan `run_resilient(..., countdown=full_jitter(n, ...))` y las lecturas usan `retry_reads` (se reemplaza su `backoff_delay` por `full_jitter`; la firma pública no cambia).
- Las escrituras a terceros nunca se reintentan si no hay clave de idempotencia. Los callbacks sí se reintentan, porque el receptor deduplica por `X-WS-Request-Id` (está documentado en la guía).

### P-RES-04 Bandeja de entrada transaccional con barrido
- `InboundRequest` funciona como outbox de entrada: primero se persiste y después se encola (`on_commit`).
- El barrido `requeue_stale_inbound` (beat cada 60 s) reencola `accepted` con más de 60 s y `processing` con más de 5 min, hasta 200 por ejecución y ordenados por `received_at`.
- Si la cola o un worker se pierden, el pedido no se pierde.

### P-RES-05 Efecto una sola vez
| Punto | Mecanismo |
|---|---|
| Entrada | `UniqueConstraint(integration, idempotency_key)`; si choca (`IntegrityError`), se relee y se responde 200 |
| Procesamiento | `select_for_update(skip_locked=True)` y salida si ya es `done` o `failed` |
| Mensaje de `conversation.open` | `client_msg_id = request_id` (unicidad existente por conversación) |
| Ejecución en Wuala | `Correction.idempotency_key` único y la cabecera `Idempotency-Key`; `running` no se reejecuta |
| Alertas | una no resuelta por huella (`UniqueConstraint` condicional) y `select_for_update` |

### P-RES-06 Degradación controlada
| Falla | Comportamiento |
|---|---|
| Wuala caído | breaker abierto → validación `error/wuala_unavailable` en menos de 1 ms, alerta `circuit.open` |
| Broker caído | 202 igualmente, alerta `broker.down`, reencolado por el barrido |
| Redis caído (producción) | la caché falla → la ingesta responde 503 `overloaded` (fail-closed: sin anti-replay ni rate no se acepta). Las lecturas sin caché siguen funcionando |
| Slack caído | breaker `slack`; las alertas siguen en la consola |
| Callback caído | breaker por integración, `exhausted` y resultado disponible por GET |

## 2. Escalabilidad

- **P-ESC-01**: ASGI sin estado; el estado compartido vive en Postgres y Redis, así que se escala con réplicas detrás del balanceador.
- **P-ESC-02**: workers separados por cola (`celery -Q ingest`, `-Q callbacks`, `-Q analytics` y `-Q default`); cada cola escala por separado. `CELERY_TASK_ROUTES` enruta por nombre de tarea.
- **P-ESC-03**: `worker_prefetch_multiplier=1` y `task_acks_late=True` en `ingest` y `callbacks`, para un reparto justo y no perder la tarea si el worker muere. Es seguro porque todas las tareas son idempotentes (P-RES-05).
- **P-ESC-04**: los conteos y listados usan índices compuestos (`status, received_at`) y paginación por cursor; ninguna ruta caliente es O(n) sobre la tabla.

## 3. Rendimiento

### P-REN-01 Ruta rápida de ingesta
Orden y coste (BR-WH):
1. Parseo de `Authorization`: O(1), sin BD.
2. Token por prefijo: 1 consulta indexada con `select_related(integration)`.
3. Scope: en memoria.
4. Rate: 1 `incr` en caché.
5. Saturación: lectura cacheada 2 s; 1 `count` indexado como máximo cada 2 s.
6. Tamaño: en memoria.
7. Firma: HMAC en memoria y 1 `cache.add`.
8. Sobre: `json.loads` con el tamaño ya acotado.
9. `INSERT`.
10. `on_commit(apply_async)`.

Total: 2 o 3 consultas a la BD y como máximo 3 operaciones de caché, sin red externa. `last_used_at` se actualiza con `update()` solo si cambió de minuto.

### P-REN-02 Caché anti-estampida (Q3 = A)
```python
def cached(key, ttl, compute, *, stale_ttl=30, lock_ttl=10, cache=None, sleep=time.sleep):
    entry = cache.get(key)                         # {"v": value, "exp": epoch}
    if entry and entry["exp"] > now(): return entry["v"]
    if cache.add(f"{key}:lock", 1, lock_ttl):      # solo un proceso recalcula
        try:
            v = compute(); cache.set(key, {"v": v, "exp": now() + ttl}, ttl + stale_ttl); return v
        finally: cache.delete(f"{key}:lock")
    if entry: return entry["v"]                    # valor anterior mientras otro recalcula
    for _ in range(10):                            # sin valor anterior: hasta 200 ms
        sleep(0.02); entry = cache.get(key)
        if entry: return entry["v"]
    return compute()                               # degradación: calcula él mismo
```
- `invalidate(key)` borra la entrada; el siguiente lector recalcula con el lock.
- Las respuestas cacheables llevan `ETag = sha256(cuerpo)[:16]` y `Cache-Control: private, max-age=<ttl>` (o `public` en la configuración del widget, U2). Si llega `If-None-Match` igual, se responde 304.

### P-REN-03 Métricas en O(1) de memoria (Q4 = A)
- Contador: `cache.incr("m:<métrica>:<YYYYmmddHHMM>")`. Si `incr` falla porque la clave no existe, se usa `add(key, 1, 3660)`.
- Histograma de latencia: 7 buckets fijos (≤5, ≤10, ≤20, ≤50, ≤100, ≤250, >250 ms) por minuto, en claves `m:lat:<bucket>:<minuto>`.
- Lectura: un `get_many` de 60 minutos × métricas. El p95 se obtiene recorriendo los buckets acumulados (O(7)).
- Sin limpieza: el TTL de 61 min acota la memoria a unas 70 claves por métrica.

### P-REN-04 Memoria y complejidad
- Purga y barridos: `values_list("id")[:500]` + `update()` por lote, sin instanciar modelos.
- Los dataclasses de valor (`Envelope`, `IssuedToken`, `Violation`, `ValidationResult`) usan `frozen=True, slots=True`.
- Las precondiciones se evalúan en O(k) (k condiciones, como máximo 50 por `validate_conditions`). El `jsonschema` compilado se cachea por `(key, version)` con `lru_cache(maxsize=128)`.

## 4. Seguridad

### P-SEG-01 Cadena de verificación del webhook
Las vistas de ingesta componen clases DRF en orden: `IntegrationTokenAuthentication` → `HasScope` → `IngestThrottle` (por token) → `check_capacity` → `SignatureCheck` → serializador del sobre. Cada eslabón tiene un error propio del catálogo.

### P-SEG-02 Modelo de amenazas (STRIDE)
| Amenaza | Vector | Control |
|---|---|---|
| Spoofing | token robado | hash, vencimiento ≤ 365 días, revocación inmediata, rotación con gracia, scopes mínimos |
| Spoofing | pedido falsificado | HMAC con secreto por integración |
| Tampering | modificación en tránsito | HMAC sobre el cuerpo exacto; HTTPS en producción |
| Repudiation | negar haber enviado | `InboundRequest` con integración, clave, prefijo del token y tiempos; log `audit` |
| Information disclosure | logs y errores | enmascarado (`wst_*`, firma, secretos); 401 sin motivo; 404 en pedidos de otra integración |
| Information disclosure | SSRF del callback | IP pública validada, sin redirecciones, conexión a la IP resuelta |
| Denial of service | inundación | rate por token, tamaño de 64 KB, load shedding, colas aisladas |
| Denial of service | destino lento | bulkhead y breaker por integración, timeout de 5 s |
| Elevation of privilege | token usado en la gestión | los tokens de integración solo autentican `/hooks/*` y `/contracts/*/validate|execute`; la gestión exige JWT de supervisor |
| Replay | reenvío de un pedido capturado | ventana de 300 s y nonce de 600 s |

### P-SEG-03 SSRF con IP fijada
`assert_safe_url` resuelve una vez y valida todas las IP. El cliente httpx usa un transporte que conecta a la IP validada, conservando `Host` y el SNI del nombre original. `follow_redirects=False`, `timeout=5`; la respuesta se lee como stream hasta 64 KB.

### P-SEG-04 Cifrado del secreto en reposo
`EncryptedCharField` (campo propio, unas 30 líneas): cifra con `Fernet(FIELD_ENCRYPTION_KEY)` al guardar y descifra al leer. Admite `MultiFernet` para rotar la clave (la primera cifra; todas descifran).
