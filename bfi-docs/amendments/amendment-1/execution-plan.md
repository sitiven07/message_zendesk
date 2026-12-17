# Plan de ejecución: Amendment 1

## Análisis

### Alcance (brownfield, aditivo)
- **Tipo**: ampliación funcional en varios componentes. Se crean módulos backend nuevos y la consola sustituye al panel de agentes. No cambia la topología de despliegue: siguen Postgres, Redis, RabbitMQ y los mismos contenedores.
- **Componentes afectados**:

| Componente | Cambio | Unidad |
|---|---|---|
| `backend/apps/integrations` | Tokens, `Integration`, `InboundRequest`, webhook, callbacks, bulkhead y backoff unificado | U1 |
| `backend/apps/contracts` (nuevo) | `Contract`, `ContractValidation`, motor de validación y API v1 | U1 |
| `backend/apps/alerts` (nuevo) | `Alert`, `raise_alert`, difusión WS y Slack | U1 |
| `backend/apps/channels_hub` (nuevo) | Adaptadores web, WhatsApp y Messenger, `Channel`, entrada y salida | U2 |
| `backend/apps/widgets` (nuevo) | `WidgetConfig`, `embed.js`, página iframe con `frame-ancestors` | U2 |
| `backend/apps/conversations` | `channel` y `external_thread_id` aditivos, hook de salida por canal, eventos WS `alert` y `metrics` | U1 y U2 |
| `apps/widget` | Modo embebido (`postMessage` y tema dinámico) | U2 |
| `packages/support-sdk` | Tipos nuevos (alertas, configuración del widget) y cliente de la API v1 | U2 y U3 |
| `apps/agent-desk` → consola | Shell, rutas diferidas, `lucide-react`, tema futurista y ocho secciones | U3 |
| `backend/apps/analytics` (nuevo) | Esquema estrella, ETL incremental, API analítica y helper de caché | U4 |
| `config/` y `infra/ci` | URLs v1, drf-spectacular, beat, settings nuevos y checks AGATE nuevos | U1 a U4 |
| `bfi-docs/amendments/amendment-1/docs` | Guía de integración y diagramas Mermaid | U4 |

### Riesgo
- **Nivel**: alto. Hay superficie de entrada externa nueva (webhooks y tokens), seguridad del iframe y un rediseño de la interfaz.
- **Mitigación**:
  - Unidades secuenciales con pruebas completas cada una.
  - Todo es aditivo (P10).
  - Git con un commit por puerta, lo que permite volver atrás.
- **Rollback**: fácil. Basta revertir al commit anterior: las migraciones son aditivas y las tablas nuevas se pueden ignorar.
- **Complejidad de pruebas**: alta. Firma y anti-replay (PBT), adaptadores con transporte simulado, ETL idempotente, interfaz con Vitest y smoke ampliado.

## Visualización

```mermaid
flowchart TD
    subgraph INCEPTION["🔵 INCEPTION (amendment-1)"]
        RA["Requirements Analysis<br/><b>COMPLETED</b>"]
        US["User Stories<br/><b>SKIP</b>"]
        WP["Workflow Planning<br/><b>IN PROGRESS</b>"]
        AD["Application Design<br/><b>EXECUTE</b>"]
        UG["Units Generation<br/><b>EXECUTE</b>"]
    end
    subgraph CONSTRUCTION["🟢 CONSTRUCTION (por unidad U1→U2→U3→U4)"]
        FD["Functional Design<br/><b>EXECUTE</b>"]
        NFRR["NFR Requirements<br/><b>EXECUTE (una vez, en U1)</b>"]
        NFRD["NFR Design<br/><b>EXECUTE (una vez, en U1)</b>"]
        ID["Infrastructure Design<br/><b>SKIP</b>"]
        CG["Code Generation<br/><b>EXECUTE</b>"]
        BT["Build and Test<br/><b>EXECUTE</b>"]
    end
    RA --> WP --> AD --> UG --> FD --> NFRR --> NFRD --> CG --> BT
    BT -->|siguiente unidad| FD
    style US fill:#BDBDBD,stroke:#424242,stroke-dasharray: 5 5,color:#000
    style ID fill:#BDBDBD,stroke:#424242,stroke-dasharray: 5 5,color:#000
    style RA fill:#4CAF50,stroke:#1B5E20,color:#fff
    style WP fill:#4CAF50,stroke:#1B5E20,color:#fff
    style AD fill:#FFA726,stroke:#E65100,color:#000
    style UG fill:#FFA726,stroke:#E65100,color:#000
    style FD fill:#FFA726,stroke:#E65100,color:#000
    style NFRR fill:#FFA726,stroke:#E65100,color:#000
    style NFRD fill:#FFA726,stroke:#E65100,color:#000
    style CG fill:#4CAF50,stroke:#1B5E20,color:#fff
    style BT fill:#4CAF50,stroke:#1B5E20,color:#fff
```

## Etapas

### 🔵 INCEPTION
- [x] Requirements Analysis: aprobada.
- [ ] User Stories: **SKIP**. Los actores (integrador, agente, administrador y cliente final) y los flujos ya están definidos en FR-01 a FR-12. Historias aparte no añaden decisiones.
- [x] Workflow Planning: este documento.
- [ ] Application Design: **EXECUTE**. Hay cinco módulos nuevos con fronteras, fachadas y dependencias que fijar: qué módulo llama a cuál, el protocolo `ChannelAdapter`, los eventos WS aditivos y la versión v1 de la API.
- [ ] Units Generation: **EXECUTE (ligera)**. Formaliza las cuatro unidades de A1-D14, con su orden, dependencias y criterios de salida.

### 🟢 CONSTRUCTION (por unidad)

| Etapa | U1 Integración | U2 Omnicanal + iframe | U3 Consola | U4 Datos + docs | Motivo |
|---|---|---|---|---|---|
| Functional Design | EXECUTE | EXECUTE | EXECUTE (ligera: mapa de pantallas y estado) | EXECUTE | reglas de negocio nuevas en cada unidad |
| NFR Requirements | EXECUTE (global) | (heredado) | (heredado) | (heredado) | las NFR-A1 son transversales; se fijan una sola vez |
| NFR Design | EXECUTE (global) | (heredado) | (heredado) | (heredado) | patrones nuevos: bulkhead, load shedding, caché anti-estampida, backoff full jitter |
| Infrastructure Design | SKIP | SKIP | SKIP | SKIP | sin infraestructura nueva: mismos servicios en compose y CI; solo variables de entorno y una entrada de beat |
| Code Generation | EXECUTE | EXECUTE | EXECUTE | EXECUTE | siempre |
| Build and Test | EXECUTE | EXECUTE | EXECUTE | EXECUTE | siempre, con BT-SMOKE y push previo a cada puerta |

### Secuencia de unidades
1. **U1**: plataforma de integración. Base de seguridad, colas y alertas de la que dependen las demás.
2. **U2**: omnicanal e iframe. Depende de U1 para resilience, bulkhead y alertas.
3. **U3**: consola. Consume las API de U1 y U2.
4. **U4**: esquema estrella, caché, documentación y diagramas. Alimenta el Inicio de la consola. Los KPIs de U3 usan primero la API de estadísticas existente y pasan a la analítica al cerrar U4.

### Puertas previstas
Application Design → Units Generation → por cada unidad: Functional Design → (solo U1: NFR Requirements → NFR Design) → Code Generation (plan y resultado) → Build and Test. Antes de presentar cada puerta se hace commit y push a `origin/main`.

## Criterios de éxito
- Los FR, SEC y NFR del amendment cumplidos y verificados por tests.
- Suites en verde, AGATE en verde (con checks nuevos), smoke ampliado y BT-SMOKE de las URLs nuevas.
- Sin regresiones: los 93 tests de pytest, los 57 de Vitest y los 7 escenarios del smoke actual siguen pasando.
