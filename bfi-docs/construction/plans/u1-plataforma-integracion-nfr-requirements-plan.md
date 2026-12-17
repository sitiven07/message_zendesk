# Plan de NFR Requirements: U1 (globales del amendment-1)

**Entrada**: NFR-A1-01..11 y SEC-A1-* (requisitos aprobados), diseño funcional de U1 y NFR vigentes del hardening (NFR-S1..S14, M1..M4, que siguen aplicando).
**Alcance**: los NFR se fijan una sola vez aquí y U2 a U4 los heredan (plan de ejecución aprobado).
**Instrucciones**: responde cada `[Answer]:` y escribe "listo" en el chat.

## Plan
- [x] Rendimiento y saturación: metas, presupuestos y forma de medirlos
- [x] Disponibilidad y resiliencia: límites por proveedor (rate, breaker, bulkhead, reintentos)
- [x] Seguridad: SEC-A1-* llevados a valores verificables, más las reglas de las extensiones nuevas (INT-WHK, DJ-API, AIN)
- [x] Mantenibilidad: cobertura y calidad de los módulos nuevos
- [x] Observabilidad
- [x] Stack: versiones de las dependencias nuevas → `tech-stack-decisions.md`

## Ya decidido (sin pregunta)
- Metas de A1-D11: lecturas cacheadas p95 < 200 ms, ingesta < 50 ms, 500 WS por proceso, full jitter, bulkhead, load shedding (1000), caché anti-estampida y bundle ≤ 250 KB.
- No hay prueba de carga automatizada (A1-D11, con su CONSEQ ya aceptado).
- Dependencias nuevas aprobadas en el diseño: `jsonschema`, `drf-spectacular` y `cryptography`. En el frontend (U3): `react-router-dom`, `@tanstack/react-query` y `lucide-react`.

---

## Question 1
¿Cómo se verifica la meta de ingesta < 50 ms sin una prueba de carga?

A) En el smoke E2E (servidor real): se envían 200 webhooks firmados en secuencia, se mide p50/p95 y falla si p95 ≥ 50 ms. En pytest solo se verifica que la vista no hace I/O externo (cliente HTTP prohibido con un mock que falla) y el número de consultas a la BD (`django_assert_max_num_queries(6)`). **(Recomendada)**
B) Solo la verificación estructural de pytest (sin medir tiempo; en Windows y CI los tiempos varían)
C) Other (please describe after [Answer]: tag below)

[Answer]: a

## Question 2
Límites por proveedor (bulkhead = llamadas simultáneas; rate = por segundo):

A) Wuala: bulkhead 10, rate 20/s (el actual). Callbacks: bulkhead 20 en total y 4 por integración. Slack: bulkhead 2, rate 1/s. Meta (U2): bulkhead 10, rate 20/s. Todos configurables por entorno. **(Recomendada)**
B) Otros valores (indícalos)
C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 3
Cobertura mínima de los módulos nuevos de U1:

A) Tienen umbral bloqueante de ramas ≥ 90 %, y ≥ 95 % en los de seguridad (`tokens.py`, `signing.py`, `auth.py`, `callbacks.py` por el SSRF): `integrations` (tokens, auth, signing, ingest, handlers, callbacks), `contracts` y `alerts`. El resto del backend mantiene su cobertura sin umbral. **(Recomendada)**
B) 100 % de ramas en todos los módulos nuevos
C) Sin umbral, solo reportada
D) Other (please describe after [Answer]: tag below)

[Answer]: a

## Question 4
¿Qué observabilidad se añade?

A) Logs JSON con `request_id`, `integration_id`, `inbound_request_id` y la duración de cada etapa (aceptar, procesar, callback), más métricas internas en caché (contadores por minuto de aceptados, rechazados por código, procesados, fallidos y p95 de ingesta) que la consola de U3 lee por `/api/v1/ops/metrics`. Sin Prometheus por ahora. **(Recomendada)**
B) Lo de A, más un endpoint `/metrics` en formato Prometheus (añade `prometheus-client` y la configuración multiproceso)
C) Other (please describe after [Answer]: tag below)

[Answer]: a
