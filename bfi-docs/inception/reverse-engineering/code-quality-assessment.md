# Evaluación de Calidad del Código — wuala-support

## Cobertura de Pruebas
- **General**: aceptable en el backend y nula en el frontend. Sin medición de cobertura.
- **Unitarias**: reglas (`render`, `condition_ok`) y cliente OpenAPI.
- **Integración**: 13 recorridos del flujo y 2 de WebSocket. **Línea base local: 19 passed (12.5 s)**.
- `manage.py check`: limpio. `makemigrations --check`: sin cambios pendientes.
- `check --deploy`: 5 avisos (HSTS, SSL redirect, cookies de sesión/CSRF no seguras y DEBUG=True por defecto).

## Indicadores de Calidad
- **Linting**: no configurado (ni ruff/flake8, ni ESLint, ni Prettier).
- **Estilo**: consistente y legible, con docstrings en español que explican el "por qué".
- **Documentación**: buena (README con arquitectura, flujo y reglas).
- **CI/CD**: inexistente.

## Deuda Técnica y Hallazgos
Severidad: 🔴 alta (puede dejar casos colgados, afectar dinero/pedidos o seguridad), 🟠 media y 🟡 baja.

1. 🔴 **Casos atascados si falla una tarea**: si `generate_ai_answer` o `run_operation` lanzan una excepción inesperada (regla mal configurada, error de BD, fallo del worker), la conversación queda para siempre en `awaiting_ai`/`awaiting_operation` y el cliente solo recibe "Sigo revisando tu caso". `max_retries=2` está declarado pero `self.retry` nunca se invoca. Tampoco hay un barrido que escale los casos atascados. (`knowledge/tasks.py`, `integrations/tasks.py`)
2. 🔴 **Corrección automática no idempotente ante reentrega de Celery**: `run_operation` llama a la API de escritura (p. ej. `cancelOrder`) **antes** de persistir la `Correction`. Con `acks_late` + `reject_on_worker_lost`, una caída del worker después de la llamada y antes del `save()` reentrega la tarea, y la operación se ejecuta dos veces. (`integrations/tasks.py:111`)
3. 🔴 **Desarrollo local sin Docker no funciona como dice el README**: sin `CELERY_BROKER_URL`, Celery apunta a `amqp://localhost` y `.delay()` lanza `OperationalError` (WinError 10061) dentro del `on_commit`, **después** de guardar: el cliente ve "Error interno" y el caso queda atascado en `awaiting_ai` (**verificado localmente**). Falta un modo local documentado (`CELERY_TASK_ALWAYS_EAGER`) o un `.env` de desarrollo.
4. 🟠 **Valores por defecto inseguros**: `DEBUG=True`, `ALLOWED_HOSTS=*`, `SECRET_KEY` fija y `CORS_ALLOW_ALL_ORIGINS=DEBUG`. Si se despliega sin variables, queda abierto. Faltan cabeceras y cookies seguras en producción. `AUTH_PASSWORD_VALIDATORS = []`.
5. 🟠 **Entradas no validadas → 500**: `int(limit)` en `views.conversation_list`/`conversation_messages` con un valor no numérico; `int(value.split(":")[1])` en el CSAT (`csat:abc`), y un CSAT fuera de rango (`csat:99`) se guarda tal cual. `before` no numérico también da error.
6. 🟠 **Reglas y facts sin validación de esquema**: el JSON de `CorrectionRule.conditions/params/body` y de `Topic.facts` se acepta sin validar (admin y API). Un `op` inexistente se ignora en silencio (`KeyError → False`), y si a un fact le falta `name` se cae la tarea (y se dispara el hallazgo 1).
7. 🟠 **Fuga de recursos HTTP**: `get_wuala_client()` crea un `httpx.Client` por tarea y nunca lo cierra.
8. 🟡 **Dependencias Python sin fijar** (`>=`, sin lock): builds no reproducibles.
9. 🟡 **Sin linter/formateador ni CI**; el frontend no tiene tests ni lint.
10. 🟡 **`dump.rdb` (volcado de Redis) presente en la raíz** del proyecto y sin ignorar en `.gitignore`.
11. 🟡 **Widget: `resume_token` nunca se envía** (`startSession` lo admite, pero `App` no lo pasa). Reanudar depende solo de `localStorage`.
12. 🟡 **`/health/` solo es liveness**: no comprueba la BD, Redis ni el broker (no sirve como readiness).
13. 🟡 Cualquier agente puede suscribirse al grupo *staff* de cualquier conversación (`conversation.subscribe`). Es aceptable para el soporte interno, pero conviene documentarlo como decisión.

## Patrones y Antipatrones
- **Buenos patrones**: capa de servicios única; publicación tras el commit; `SKIP LOCKED` para la asignación concurrente; idempotencia de mensajes; secuencia anti-obsoletos; HTTP fuera de las transacciones; mock vía transporte (mismo camino de código); colas Celery separadas; usuario no root en Docker; SDK con reconexión, backoff, jitter y outbox; notas internas aisladas por grupo.
- **Antipatrones**: escritura externa antes de persistir la intención (hallazgo 2); excepciones genéricas sin compensación en las tareas (1); valores por defecto de desarrollo en `settings.py` de producción (4); configuración JSON sin esquema (6); uso de la función "privada" `services._store_message` desde otros módulos (`integrations`).
