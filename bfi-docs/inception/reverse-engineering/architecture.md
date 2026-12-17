# Arquitectura del Sistema — wuala-support

## Visión General
Monorepo con un **monolito modular Django (ASGI)** que atiende HTTP (DRF) y WebSocket (Channels). El trabajo lento (IA, llamadas a Wuala, asignación periódica) corre en **Celery** sobre RabbitMQ, con colas separadas `default`, `ai` e `integrations`. El estado compartido vive en Postgres, y Redis hace de capa de canales y de caché de presencia. Hay dos SPAs React (widget y panel) que comparten un SDK TypeScript.

## Diagrama de Arquitectura

```mermaid
flowchart LR
  W[Widget React] -- "WS /ws/chat + POST /api/widget/session" --> API
  D[Panel agentes React] -- "WS /ws/agent + REST JWT" --> API
  API["Django ASGI: Channels + DRF"] <--> R[("Redis: canales y presencia")]
  API --> PG[("Postgres")]
  API -- "tareas" --> MQ[["RabbitMQ"]]
  MQ --> WK["Celery workers: default, ai, integrations"]
  WK --> PG
  WK -- "eventos" --> R
  WK -- "OpenAPI" --> WU["API Wuala"]
  WK -- "opcional" --> AI["Anthropic Messages API"]
  B["Celery beat"] --> MQ
```

## Descripción de Componentes
### apps.accounts
- **Propósito**: perfil `Agent` (nivel, estado, capacidad, categorías, supervisor), login JWT y autenticación del WebSocket.
- **Dependencias**: SimpleJWT, `django.core.signing` (token del widget).
- **Tipo**: Aplicación.

### apps.conversations
- **Propósito**: casos, mensajes, eventos, macros; **capa de servicios** (`services.py`) como única puerta de escritura; consumers WS; asignación; presencia; tareas periódicas.
- **Dependencias**: accounts, knowledge (engine), integrations (corrections).
- **Tipo**: Aplicación.

### apps.knowledge
- **Propósito**: catálogo (Category/Topic), artículos, reglas de corrección; **motor de flujo** (`engine.py`, máquina de estados del bot); IA (`ai.py`).
- **Dependencias**: conversations.services.
- **Tipo**: Aplicación.

### apps.integrations
- **Propósito**: cliente OpenAPI genérico por `operationId`, evaluación de reglas, transporte simulado, registro `Correction`, tareas `run_operation` y `execute_correction`.
- **Dependencias**: knowledge, conversations, httpx, PyYAML.
- **Tipo**: Aplicación.

### apps/widget, apps/agent-desk
- **Tipo**: Cliente (SPA React + Vite, servida por nginx, que hace proxy de `/api` y `/ws` al backend).

### packages/support-sdk
- **Tipo**: Cliente compartido (WS con reconexión, heartbeat, outbox, ack por `ref` y fusión de mensajes).

## Flujo de Datos

```mermaid
sequenceDiagram
  participant C as Widget
  participant S as Django services
  participant E as engine
  participant Q as Celery integrations
  participant WU as API Wuala
  participant A as Panel agente
  C->>S: message.send con order_id
  S->>E: handle en transaccion con lock
  E->>Q: run_operation on_commit
  Q->>WU: getOrder y getGrillaManagement
  Q->>Q: evaluate reglas
  alt regla api sin aprobacion
    Q->>WU: cancelOrder
    Q->>S: deliver_answer
    S-->>C: message.new y pregunta de solucion
  else regla requiere aprobacion
    Q->>S: Correction PROPOSED y escalate
    S-->>A: conversation.assigned
    A->>S: correction.approve
    S->>Q: execute_correction
    Q->>WU: cancelOrder
    S-->>C: message.new confirmacion
  end
```

## Puntos de Integración
- **APIs externas**: API Wuala (OpenAPI `specs/wuala-openapi.yaml`; modo `mock` o `live`) y Anthropic Messages API (opcional, `AI_PROVIDER=anthropic`).
- **Bases de datos**: Postgres (producción) y SQLite (desarrollo/tests).
- **Servicios de terceros**: RabbitMQ (broker) y Redis (channel layer y caché).

## Componentes de Infraestructura
- **IaC**: no hay (ni CDK, ni Terraform, ni CloudFormation).
- **Modelo de despliegue**: `docker-compose.yml` con postgres, redis, rabbitmq, migrate+seed, backend (uvicorn con 2 workers), worker, beat, widget (nginx) y agent-desk (nginx).
- **Red**: red por defecto de compose; puertos 8000, 5173, 5174 y 15672 expuestos.
- **Modo local sin Docker**: SQLite, `InMemoryChannelLayer` y `LocMemCache`. **Celery sigue apuntando a `amqp://localhost`**: sin RabbitMQ hay que usar `CELERY_TASK_ALWAYS_EAGER=1` o las tareas no corren (hallazgo).
