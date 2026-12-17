# Componentes lógicos: amendment-1 (U1)

## Infraestructura (sin servicios nuevos)

| Componente | Producción | Local | Uso nuevo en U1 |
|---|---|---|---|
| Postgres 16 | compose y CI | SQLite | tablas de integración, contratos y alertas; índices `(status, received_at)` |
| Redis 7 (caché) | `django-redis` | LocMem (1 proceso) | bulkhead, rate por token, nonces, conteo de saturación (2 s), `cached()`, métricas por minuto |
| Redis 7 (channel layer) | Channels | InMemory | evento WS `alert` en `AGENTS_GROUP` |
| RabbitMQ 3.13 (broker) | Celery | eager | colas `ingest`, `callbacks`, `analytics` y `default` |
| Celery beat | contenedor beat | n/a (las tareas se prueban directamente) | `requeue_stale_inbound` (60 s), `purge_integration_data` (diario 03:00), `escalate_stuck_conversations` (existente, 30 s) |

## Componentes lógicos de aplicación

```mermaid
flowchart LR
    subgraph Borde["Ruta rápida (ASGI)"]
      A1[IntegrationTokenAuthentication] --> A2[HasScope] --> A3[IngestThrottle] --> A4[check_capacity] --> A5[SignatureCheck] --> A6[EnvelopeSerializer] --> A7[(InboundRequest)]
    end
    A7 -- on_commit --> Q1[[cola ingest]]
    subgraph Workers
      Q1 --> W1[process_inbound<br/>run_resilient]
      W1 --> HR{registro de handlers}
      HR --> CS[contracts.services] --> CE[ContractEngine]
      HR --> CVS[conversations.services]
      HR --> ALS[alerts.services]
      CE --> OUT
      W1 -- callback --> Q2[[cola callbacks]] --> W2[deliver_callback]
      W2 --> OUT
      ALS -- on_commit --> Q2 --> W3[send_slack] --> OUT
    end
    subgraph OUT["Salida protegida"]
      B1[CircuitBreaker] --> B2[RateLimiter] --> B3[Bulkhead] --> B4[httpx timeout=]
    end
    B4 --> WAPI[(Wuala)]
    B4 --> EXT[(Callback / Slack)]
    ALS -- on_commit --> RT((AGENTS_GROUP WS))
    subgraph Transversal
      C1[config.cache.cached]
      C2[ops.metrics]
      C3[logging JSON + máscara]
      C4[EncryptedCharField]
    end
```

## Catálogo

| Id | Componente | Ubicación | Configuración (por defecto) |
|---|---|---|---|
| LC-01 | `IntegrationTokenAuthentication` | `integrations/auth.py` | `TOKEN_DEFAULT_DAYS=90`, `TOKEN_MAX_DAYS=365` |
| LC-02 | `HasScope` | `integrations/auth.py` | catálogo cerrado de 4 scopes |
| LC-03 | `IngestThrottle` | `integrations/auth.py` (usa `RateLimiter`) | `INGEST_RATE=120/m` |
| LC-04 | `check_capacity` | `integrations/ingest.py` | `INGEST_MAX_PENDING=1000`, histéresis del 80 %, caché 2 s |
| LC-05 | `SignatureCheck` y `signing` | `integrations/signing.py` | `SIGNATURE_WINDOW_S=300`, nonce TTL 600 |
| LC-06 | Registro de handlers | `integrations/handlers.py` | 5 tipos (U2: +1) |
| LC-07 | `process_inbound` | `integrations/tasks.py`, cola `ingest` | 3 intentos, base 1 s, tope 30 s |
| LC-08 | `deliver_callback` | `integrations/tasks.py`, cola `callbacks` | 5 intentos, base 2 s, tope 60 s; bulkhead 20 / 4 por integración |
| LC-09 | `requeue_stale_inbound` y `purge_integration_data` | `integrations/tasks.py` | 60 s / diaria; lote de 500; `RETENTION_DAYS=30` |
| LC-10 | `ContractEngine` | `contracts/engine.py` | presupuesto de 5 s; `lru_cache` de esquemas compilados (128) |
| LC-11 | `raise_alert` y `notify` | `alerts/services.py`, `alerts/notify.py` | `ALERT_SILENCE_S=300`; Slack bulkhead 2, rate 1/s |
| LC-12 | `Bulkhead` | `integrations/resilience.py` | `BULKHEAD_WUALA=10`, `_META=10`, `_SLACK=2`, `_CALLBACKS=20`, `_CALLBACKS_PER_INTEGRATION=4`; TTL 60 |
| LC-13 | `full_jitter` y hooks del breaker | `integrations/resilience.py` | — |
| LC-14 | `cached` / `invalidate` / `etag_for` | `config/cache.py` | `stale_ttl=30`, `lock_ttl=10`, espera de 200 ms |
| LC-15 | `ops.metrics` (`incr`, `observe_latency`, `snapshot`) | `config/metrics.py` | TTL 3660 s; 7 buckets |
| LC-16 | `EncryptedCharField` | `config/fields.py` | `FIELD_ENCRYPTION_KEY` (lista separada por comas para `MultiFernet`) |
| LC-17 | Filtro de máscara ampliado | `config/logging.py` | patrones `wst_[a-z2-7]{8}_\S+`, `sha256=[0-9a-f]+`, `signing_secret` |
| LC-18 | Ruteo de colas | `config/settings.py` | `CELERY_TASK_ROUTES`, `acks_late` y `prefetch=1` en `ingest` y `callbacks` |
| LC-19 | Gate de cobertura por archivo | `scripts/coverage_gate.py` | umbrales NFR-M5 |
| LC-20 | Checks AGATE nuevos | `infra/ci/architecture-gate.sh` | AGATE-15: imports entre apps solo por fachada. AGATE-16: las vistas de ingesta no importan `httpx` ni `OpenAPIClient`. AGATE-17: toda tarea nueva enrutada a una cola |

## Configuración de procesos en producción (documentación, sin infraestructura nueva)

```
backend   : uvicorn/daphne (N réplicas)
worker    : celery -A config worker -Q default -c 4
worker-in : celery -A config worker -Q ingest -c 8 --prefetch-multiplier=1
worker-cb : celery -A config worker -Q callbacks -c 8 --prefetch-multiplier=1
worker-an : celery -A config worker -Q analytics -c 1      (U4)
beat      : celery -A config beat
```
El `docker-compose.yml` actual tiene un solo worker. En U1 se le añade `-Q default,ingest,callbacks`, para que funcione con un solo contenedor, y la separación queda documentada en el README.
