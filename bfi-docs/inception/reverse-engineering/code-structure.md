# Estructura del Código — wuala-support

## Sistema de Build
- **Tipo**: pip (`backend/requirements*.txt`) y npm workspaces (`package.json` raíz: `apps/*`, `packages/*`).
- **Configuración**: `Makefile` (backend, worker, beat, seed, widget, desk), `docker-compose.yml`, `backend/pytest.ini`, `tsconfig.json` por paquete y `vite.config.ts` con proxy a `/api` y `/ws`.

## Módulos Clave

```mermaid
flowchart TB
  subgraph backend
    CFG[config: settings, asgi, celery, urls]
    ACC[accounts]
    CONV[conversations]
    KN[knowledge]
    INT[integrations]
  end
  CONV --> ACC
  CONV --> KN
  KN --> CONV
  INT --> KN
  INT --> CONV
  CONV --> INT
```

### Inventario de Archivos Existentes
**Backend**
- `backend/config/settings.py`: configuración por variables de entorno (DB, Redis, Celery, JWT, SUPPORT, AI, INTEGRATIONS).
- `backend/config/settings_test.py`: SQLite en memoria, Celery eager, mock e IA `kb`.
- `backend/config/asgi.py`: router HTTP/WS con `AllowedHostsOriginValidator` y auth por query token.
- `backend/config/urls.py`: admin, `/health/`, `/api/auth/`, `/api/`, `/api/knowledge/`.
- `backend/config/celery.py`: app Celery.
- `backend/apps/accounts/models.py`: modelo `Agent`.
- `backend/apps/accounts/ws_auth.py`: token firmado del widget y JWT para el WS.
- `backend/apps/accounts/views.py`, `urls.py`: `me`, token y refresh.
- `backend/apps/conversations/models.py`: Customer, Conversation, Message (idempotencia `client_msg_id`), ConversationEvent, CannedResponse.
- `backend/apps/conversations/services.py`: capa de servicios (abrir, mensajes, escalar, asignar, aceptar, resolver, transferir, estado del agente).
- `backend/apps/conversations/assignment.py`: asignación por lotes con `SKIP LOCKED`.
- `backend/apps/conversations/consumers.py`: `CustomerConsumer` y `AgentConsumer` (protocolo JSON, rate limit, ack).
- `backend/apps/conversations/realtime.py`: publicación en grupos tras el commit.
- `backend/apps/conversations/presence.py`: contador de sockets por agente en caché.
- `backend/apps/conversations/tasks.py`: asignar, marcar offline, reencolar huérfanos, cerrar inactivos.
- `backend/apps/conversations/views.py`, `serializers.py`, `urls.py`: REST (sesión del widget, listas, mensajes, eventos, macros, agentes, estadísticas).
- `backend/apps/knowledge/models.py`: Category, Topic, Article, CorrectionRule.
- `backend/apps/knowledge/engine.py`: máquina de estados del bot.
- `backend/apps/knowledge/ai.py`: búsqueda por palabras clave y redacción opcional con LLM.
- `backend/apps/knowledge/tasks.py`: `generate_ai_answer`.
- `backend/apps/knowledge/views.py`, `urls.py`: CRUD de catálogo, artículos y reglas (escritura solo para supervisores).
- `backend/apps/knowledge/management/commands/seed_support.py`: semilla idempotente y datos demo.
- `backend/apps/integrations/openapi.py`: cliente OpenAPI genérico.
- `backend/apps/integrations/rules.py`: `lookup`, `render`, `condition_ok`, `gather_facts`, `evaluate`.
- `backend/apps/integrations/tasks.py`: `run_operation` y `execute_correction`.
- `backend/apps/integrations/services.py`: aprobar y rechazar correcciones.
- `backend/apps/integrations/mock_transport.py`: API Wuala simulada.
- `backend/apps/integrations/models.py`: `Correction`.
- `backend/apps/integrations/specs/wuala-openapi.yaml`: spec con 6 operaciones.
- `backend/tests/*`: 19 tests (flujo, reglas, WebSocket).
- `backend/Dockerfile`: python 3.12-slim, usuario no root, uvicorn.

**Frontend**
- `packages/support-sdk/src/socket.ts`: `SupportSocket`.
- `packages/support-sdk/src/messages.ts`: merge de mensajes, URLs e IDs de cliente.
- `packages/support-sdk/src/types.ts`: tipos del protocolo.
- `apps/widget/src/App.tsx`, `Chat.tsx`, `useChat.ts`, `session.ts`, `styles.css`.
- `apps/agent-desk/src/App.tsx`, `useDesk.ts`, `store.ts` (reducer), `api.ts` (JWT con refresh único), `components/*` (Sidebar, ConversationView, Composer, ContextPanel, StatsBar, format).
- `apps/*/Dockerfile`, `apps/*/nginx.conf`: build multi-stage y proxy.

## Patrones de Diseño
### Capa de servicios (Service Layer)
- **Ubicación**: `conversations/services.py` e `integrations/services.py`.
- **Propósito**: un único punto de escritura, transaccional, con publicación tras el commit.
- **Implementación**: `@transaction.atomic`, `select_for_update(of=("self",))`, `transaction.on_commit`.

### Máquina de estados
- **Ubicación**: `knowledge/engine.py` (`STATE_HANDLERS`).
- **Propósito**: implementar el diagrama "Base de conocimiento nivel 1".

### Motor de reglas declarativo
- **Ubicación**: `integrations/rules.py` y `CorrectionRule`.
- **Propósito**: cambiar el comportamiento sin tocar código (se edita en el admin).

### Secuencia anti-obsoletos (`seq`)
- **Ubicación**: `engine._next_seq` / `is_current`.
- **Propósito**: descartar resultados de tareas que ya no corresponden al estado actual.

### Idempotencia
- **Ubicación**: `Message.client_msg_id` (constraint única) y `execute_correction` (solo desde APPROVED).

## Dependencias Críticas
### Django 5.2 / DRF 3.15 / Channels 4.1
- **Uso**: núcleo HTTP, REST y WebSocket.
### Celery 5.4
- **Uso**: IA, integraciones y tareas periódicas.
### httpx
- **Uso**: cliente OpenAPI y llamadas al LLM (`MockTransport` en mock).
### React 18 / Vite 5 / TypeScript 5
- **Uso**: SPAs.
