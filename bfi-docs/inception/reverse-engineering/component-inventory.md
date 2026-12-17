# Inventario de Componentes — wuala-support

## Paquetes de Aplicación
- `backend/` (Django: accounts, conversations, knowledge, integrations): API, WebSocket, bot, reglas, integraciones y tareas.
- `apps/widget`: chat del cliente.
- `apps/agent-desk`: panel de agentes.

## Paquetes de Infraestructura
- `docker-compose.yml` y Dockerfiles (backend, widget y agent-desk) con nginx: Docker Compose, entorno local y demo. No hay IaC de nube.

## Paquetes Compartidos
- `packages/support-sdk`: cliente WebSocket, tipos y utilidades de mensajes.

## Paquetes de Prueba
- `backend/tests`: integración (flujo completo con Celery eager y mock), unitaria (reglas y cliente OpenAPI) y WebSocket (Channels `WebsocketCommunicator`).
- Frontend: **sin tests** (solo `tsc --noEmit`).

## Conteo Total
- **Paquetes totales**: 5
- **Aplicación**: 3
- **Infraestructura**: 1 (compose/Docker)
- **Compartidos**: 1
- **Prueba**: 1 (backend)
