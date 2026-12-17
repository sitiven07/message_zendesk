# Servicios y orquestación: Amendment 1

Principios:
- **Fachadas**: cada app expone `services.py`. Las vistas y las tareas solo orquestan. Las reglas viven en los servicios o motores.
- **Transacciones**: las escrituras en `transaction.atomic`; los efectos externos (WS, colas, Slack) en `on_commit`.
- **Colas**:

| Cola | Tareas | Motivo |
|---|---|---|
| `default` | tareas actuales (bot, correcciones, asignación) | sin cambios |
| `ingest` | `process_inbound`, `omnichannel.deliver` | pedidos entrantes y canales |
| `callbacks` | `deliver_callback`, `alerts.send_slack` | salientes a terceros, no bloquean el chat |
| `analytics` | `run_etl` | lotes largos aislados |

## S-1 Ingesta de pedidos externos (U1)
```
POST /api/v1/hooks/inbound/
 └ IntegrationTokenAuthentication → HasScope("hooks:write")
 └ ingest.check_capacity()          ── >N pendientes → 503 + Retry-After (alerta "ingest.shedding")
 └ ingest.parse_envelope()          ── 413 / 422
 └ signing.verify() + claim_nonce() ── si la integración exige HMAC → 401 replay/firma
 └ ingest.accept()                  ── unique(integration, idempotency_key) → (req, created)
 └ on_commit: safe_delay(process_inbound, queue="ingest")
 └ 202 {request_id, status_url}  |  200 si es repetido
process_inbound → run_resilient → handlers.handle(req) → req.done/failed
 └ si hay callback_url: safe_delay(deliver_callback, queue="callbacks")
deliver_callback → assert_safe_url → bulkhead("callback") → post_signed; reintentos full jitter (5, tope 60 s)
 └ agotado → alerts.raise_alert("callback.exhausted")
```
Handlers registrados en U1: `contract.validate` y `contract.execute` (→ contracts.services), `conversation.open` y `note.create` (→ conversations.services) y `alert.raise` (→ alerts.services).

## S-2 Validación y ejecución por contrato (U1)
```
contracts.services.validate(key, data, origin)
 └ get_contract(key)                 (caché por clave y versión)
 └ schema.validate(input_schema)     → invalid (violaciones de entrada), sin llamar a Wuala
 └ ContractEngine.validate:
      lookups (GET, retry_reads + breaker + bulkhead) → facts
      preconditions (condition_ok) → violaciones con mensaje
 └ guarda ContractValidation (status, facts, violations, duration)
 └ si status == error → alerts.raise_alert("contract.error")
contracts.services.execute(...)
 └ validate → si no es valid: devuelve la validación (no ejecuta)
 └ requires_approval → crea Correction(proposed) y reusa el flujo de aprobación existente
 └ si no: ejecuta action_operation con idempotency_key (los running no se reejecutan)
```
Desde la consola y el webhook se usa la misma fachada. El bot podrá invocarla en el futuro, sin cambios en la fachada.

## S-3 Alertas (U1)
```
raise_alert → select_for_update por fingerprint abierto
   dentro de la ventana de silencio → count += 1, last_seen
   fuera de ella                    → nueva Alert
 └ on_commit: notify.broadcast (WS "alert" a AGENTS_GROUP)
 └ severity ≥ warning y es nueva o salió del silencio → safe_delay(send_slack, queue="callbacks")
Suscripciones (AlertsConfig.ready): dispatch.on_broker_down, resilience.on_breaker_open
Barridos: escalate_stuck_conversations → raise_alert("conversations.stuck")
```

## S-4 Omnicanal (U2)
```
GET  /api/v1/channels/{kind}/webhook/?channel=ID  → adapter.challenge (hub.verify_token)
POST /api/v1/channels/{kind}/webhook/?channel=ID  → adapter.verify (X-Hub-Signature-256) → parse
   → InboundRequest(type="channel.message", key=id externo) → 200 inmediato → process_inbound
handler "channel.message" → omnichannel.services.ingest:
   find_open_by_thread o open_conversation(channel, thread) → post_customer_message(client_msg_id=id externo)
   → el motor del bot responde igual que en la web
Salida: conversations.services → hooks de salida (on_commit) → si conv.channel no es web:
   safe_delay(omnichannel.deliver, msg_id, queue="ingest") → adapter.send (resilience + bulkhead("meta"))
```

## S-5 Widget embebido (U2)
```
<script src=/embed.js data-widget=KEY> → lanzador → iframe src=/embed/frame/KEY/
/embed/frame/KEY/ (Django): CSP frame-ancestors = allowed_origins(KEY); HTML mínimo → assets WIDGET_ASSET_BASE
widget (modo embed) → GET /api/v1/widget/KEY/config (ETag) → tema → sesión (registra el origen; 403 si no está permitido)
consola (editor) → iframe de vista previa → postMessage {t:"preview:config"} validado por origen
publicar → version+1 → invalidate(config KEY) → los clientes reciben la nueva configuración por ETag
```

## S-6 Analítica y caché (U4)
```
beat 60 s → safe_delay(run_etl, queue="analytics")
run_etl: lock global (cache.add) → por loader: extract(watermark, chunk=500) → iterator() + values()
         → bulk_create(update_conflicts) → watermark; O(Δ) por ejecución y memoria acotada por chunk
API → queries.kpis/series → config.cache.cached(ttl=15–60 s, anti-estampida)
Consola → TanStack Query (staleTime) + evento WS "metrics" → invalidateQueries(["kpis"])
```

## S-7 Consola (U3)
- `AppShell`: barra lateral con iconos, rutas con `lazy()` y `Suspense` con esqueletos.
- `QueryClient`: reintentos de GET con backoff y sin reintento en mutations.
- `useRealtime`: una sola conexión WS de agente, que despacha `alert`, `metrics` y `queue.changed` a invalidaciones de queries y al almacén de toasts.
- Cada feature: `api.ts` (claves y funciones), `Page.tsx` y componentes locales. El kit `ui/` no conoce el dominio.
