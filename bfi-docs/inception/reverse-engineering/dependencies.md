# Dependencias — wuala-support

## Dependencias Internas

```mermaid
flowchart LR
  WID[apps/widget] --> SDK[packages/support-sdk]
  DESK[apps/agent-desk] --> SDK
  WID -. "HTTP y WS" .-> BE[backend]
  DESK -. "HTTP y WS" .-> BE
```

### widget / agent-desk dependen de support-sdk
- **Tipo**: compilación (workspace `*`, importa TS fuente).
- **Razón**: protocolo WS y tipos compartidos.

### Dentro del backend
- `conversations ↔ knowledge`: dependencia circular resuelta con imports diferidos (`from apps.knowledge import engine` dentro de las funciones).
- `conversations → integrations` (consumer de correcciones) e `integrations → conversations/knowledge`: también con imports diferidos.

## Dependencias Externas (backend, `requirements.txt`)
| Paquete | Versión | Propósito | Licencia |
|---|---|---|---|
| Django | >=5.2,<5.3 | framework | BSD-3 |
| djangorestframework | >=3.15 | REST | BSD-3 |
| djangorestframework-simplejwt | >=5.3 | JWT | MIT |
| channels | >=4.1 | WebSocket | BSD-3 |
| channels-redis | >=4.2 | capa de canales | BSD-3 |
| celery | >=5.4 | tareas | BSD-3 |
| django-cors-headers | >=4.4 | CORS | MIT |
| uvicorn[standard] | >=0.30 | ASGI | BSD-3 |
| httpx | >=0.27 | HTTP cliente | BSD-3 |
| PyYAML | >=6.0 | spec OpenAPI | MIT |
| psycopg[binary] | >=3.2 | Postgres | LGPL-3 |
| dj-database-url | >=2.2 | DATABASE_URL | BSD-2 |

**Observación**: todas con `>=` y sin archivo de bloqueo (lock), así que los builds no son reproducibles. El frontend sí tiene `package-lock.json`.

## Dependencias Externas (frontend)
react / react-dom ^18.3.1, vite ^5.4, @vitejs/plugin-react ^4.3 y typescript ^5.5 (todas MIT).
