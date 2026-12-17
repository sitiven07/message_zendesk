# Stack Tecnológico — wuala-support

## Lenguajes
- Python 3.12 (Docker) / 3.13 (validado localmente): backend.
- TypeScript 5.5: SDK y SPAs.

## Frameworks
- Django 5.2: núcleo web y ORM.
- Django REST Framework 3.15 + SimpleJWT 5.3: API REST y autenticación de agentes.
- Channels 4.1 + channels-redis 4.2: WebSocket.
- Celery 5.4: tareas asíncronas y periódicas.
- React 18.3 + Vite 5.4: SPAs.

## Infraestructura
- Postgres 16: base de datos.
- Redis 7: channel layer y caché de presencia.
- RabbitMQ 3.13: broker de Celery.
- nginx 1.27: estáticos de las SPAs y proxy de `/api` y `/ws`.
- uvicorn: servidor ASGI.

## Herramientas de Build
- pip, npm workspaces, Vite, Docker y Make.

## Herramientas de Prueba
- pytest 8, pytest-django 4.8, pytest-asyncio 0.23 y channels.testing.
- **Sin** linter, formateador, cobertura ni tests de frontend configurados.
