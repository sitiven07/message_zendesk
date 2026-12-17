# Dependencias entre componentes: Amendment 1

## Reglas
1. Las dependencias son **unidireccionales**: dominio → infraestructura. El dominio de mayor nivel depende del de menor nivel, nunca al revés.
2. Las dependencias que irían "hacia arriba" se **invierten con un registro de hooks**, que se suscribe en `AppConfig.ready()`:
   - `alerts` → `dispatch.on_broker_down` y `resilience.on_breaker_open`.
   - `omnichannel` → `conversations.services.register_outbound_hook`.
3. Entre apps solo se importa `services.py` (la fachada), modelos en modo lectura o `realtime`/`dispatch`. Un check AGATE nuevo lo verifica: ninguna app importa `tasks`, `engine` o `api_v1` de otra.
4. El frontend sigue el mismo criterio: `features/*` → `ui/`, `app/` y `support-sdk`. Ninguna feature importa a otra; lo compartido sube a `app/` o a `ui/`.

## Matriz (fila depende de columna)

| ↓ depende de → | config | realtime/dispatch | resilience | conversations | knowledge | integrations | contracts | alerts | omnichannel | widgets | analytics |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **realtime/dispatch** | ✔ | – | | | | | | | | | |
| **resilience** | ✔ | | – | | | | | | | | |
| **alerts** | ✔ | ✔ | (hook) | | | | | – | | | |
| **conversations** | ✔ | ✔ | | – | ✔ | | | ✔ | (hook) | | |
| **integrations** | ✔ | ✔ | ✔ | ✔ | ✔ | – | ✔* | ✔ | | | |
| **contracts** | ✔ | ✔ | ✔ | ✔ (notas) | | ✔ (openapi, rules, Correction) | – | ✔ | | | |
| **omnichannel** | ✔ | ✔ | ✔ | ✔ | | ✔ (InboundRequest) | | ✔ | – | | |
| **widgets** | ✔ | | | | | | | | ✔ (Channel) | – | |
| **analytics** | ✔ | ✔ | | ✔ (lectura) | ✔ (lectura) | ✔ (lectura) | ✔ (lectura) | | ✔ (lectura) | | – |

\* `integrations.handlers` llama a `contracts.services`, mientras que `contracts` usa `integrations.openapi`, `rules` y `Correction`. A nivel de **módulo** no hay ciclo: `handlers.py` importa `contracts.services` de forma diferida dentro del handler registrado, y `contracts` nunca importa `handlers`. El check AGATE de ciclos analiza imports de módulo, no de paquete.

## Flujo de datos

```mermaid
flowchart LR
    subgraph Externos
      SL[Slack / Wuala / herramientas]
      META[WhatsApp / Messenger]
      WEB[Sitio del cliente<br/>embed.js]
      WAPI[(API Wuala<br/>OpenAPI)]
    end
    subgraph Backend
      HK[integrations<br/>webhook Bearer]
      CH[omnichannel<br/>adaptadores]
      WG[widgets<br/>config + frame]
      CT[contracts<br/>motor]
      CV[conversations<br/>services]
      AL[alerts]
      AN[analytics<br/>ETL estrella]
      Q[[Celery<br/>ingest · callbacks · analytics]]
      RT((Channels WS))
      PG[(Postgres OLTP)]
      ST[(Esquema estrella)]
      CA[(Redis caché)]
    end
    subgraph Front
      CON[Consola]
      WID[Widget iframe]
    end
    SL -->|Bearer + HMAC| HK --> Q
    META -->|firma Meta| CH --> Q
    Q --> CT -->|lecturas resilientes| WAPI
    Q --> CV
    CT --> AL
    Q -->|callback firmado| SL
    CV -->|hook salida| CH -->|send| META
    WEB --> WID -->|WS| RT --> CV
    WG --> WID
    CV --> PG
    CT --> PG
    AN -->|O de delta| PG
    AN --> ST
    AL --> RT --> CON
    CON -->|/api/v1| CT & HK & WG & AL & AN
    AN & WG & CT -.-> CA
```

## Patrones de comunicación

| De → a | Mecanismo | Síncrono/asíncrono | Garantía |
|---|---|---|---|
| Externo → webhook | HTTP 202 | asíncrono (cola `ingest`) | al menos una vez + idempotencia (clave única) |
| Tarea → Wuala | HTTP con resilience | síncrono en el worker | reintentos solo en lecturas; escrituras con idempotency key |
| Backend → tercero (callback, Slack) | HTTP firmado | asíncrono (cola `callbacks`) | al menos una vez, full jitter, alerta si se agota |
| Dominio → consola | WS `AGENTS_GROUP` | push tras el commit | a lo sumo una vez; la consola revalida por REST al reconectar |
| embed.js ↔ widget ↔ consola | `postMessage` | asíncrono | validación de origen y esquema |
| OLTP → estrella | ETL por marca de agua | lotes cada 60 s | idempotente y reanudable |
