# Plan de NFR Design: U1 (patrones globales del amendment-1)

**Entrada**: `u1-plataforma-integracion/nfr-requirements/` (aprobado).
**Instrucciones**: responde cada `[Answer]:` y escribe "listo" en el chat.

## Plan
- [x] Patrones de resiliencia: bulkhead, breaker por destino, full jitter, reencolado, efecto una sola vez → `nfr-design-patterns.md`
- [x] Patrones de escalabilidad: colas separadas, workers por cola, ASGI stateless
- [x] Patrones de rendimiento: ruta rápida de ingesta, caché anti-estampida, métricas O(1)
- [x] Patrones de seguridad: cadena de verificación del webhook, SSRF, cifrado del secreto, enmascarado
- [x] Componentes lógicos y su configuración → `logical-components.md`

## Categorías resueltas sin pregunta
| Categoría | Resolución |
|---|---|
| Escalabilidad | Escalado horizontal: réplicas ASGI sin estado y workers Celery por cola (`-Q ingest`, `-Q callbacks`, `-Q analytics`, `-Q default`). Proyección: sin datos de volumen; el diseño no tiene cuellos O(n) en la ruta caliente |
| Seguridad (modelo de amenazas) | Fijado en FD y NFR: robo y reutilización de token (hash, vencimiento, revocación), replay (nonce), falsificación (HMAC), SSRF, inundación (rate y shedding) y fuga en logs (enmascarado). Se documenta como tabla STRIDE |

---

## Question 1
Cuando el bulkhead de un proveedor está lleno, ¿qué hace la tarea?

A) Falla rápido con `TransientError("bulkhead_full")` y la tarea se reintenta con full jitter. No bloquea el hilo del worker, así que el resto de la cola sigue avanzando. **(Recomendada)**
B) Espera hasta 500 ms a que se libere un cupo y luego falla (menos reintentos, pero el worker queda ocupado esperando)
C) Other (please describe after [Answer]: tag below)

[Answer]: a

## Question 2
¿Cómo se implementa el bulkhead sobre la caché (Redis en producción)?

A) Cupos con nombre: N claves `bh:<proveedor>:<i>`, que se toman con `cache.add` (atómico) y un TTL de 60 s, y se liberan con `delete`. Si un worker muere, el cupo caduca solo, sin fugas. Coste O(N) con N ≤ 20. **(Recomendada)**
B) Un contador `incr`/`decr`. Es O(1), pero si un worker muere a mitad, el contador queda inflado hasta un reinicio manual.
C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 3
¿Qué patrón anti-estampida usa `cached()`?

A) Lock de recomputación más valor anterior: al vencer, un solo proceso recalcula (lock con `cache.add`) y los demás reciben el valor anterior, que se guarda con `stale_ttl` extra. Si no hay valor anterior, esperan hasta 200 ms en pasos de 20 ms y, si nadie terminó, calculan ellos. **(Recomendada)**
B) Expiración temprana probabilística (XFetch): cada lector puede adelantarse al vencimiento con una probabilidad creciente. Sin locks, pero menos predecible y más difícil de probar.
C) Other (please describe after [Answer]: tag below)

[Answer]: a

## Question 4
¿Cómo se guardan las métricas internas por minuto (NFR-O2)?

A) Una clave por métrica y minuto (`m:<métrica>:<yyyymmddHHMM>`, `incr`, TTL de 61 min). El histograma de latencia usa 7 buckets por minuto. Leer la última hora cuesta 60 claves por métrica en un `get_many`. Memoria acotada y sin tareas de limpieza. **(Recomendada)**
B) Guardar las métricas en una tabla de la BD (más duradero, pero escribe en cada pedido)
C) Other (please describe after [Answer]: tag below)

[Answer]: a
