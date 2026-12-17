# Plan de Application Design: Amendment 1

**Entrada**: `requirements.md` (aprobado) y `execution-plan.md` (aprobado).
**Instrucciones**: responde cada `[Answer]:` con una letra. Cuando termines, escribe "listo" en el chat. **(Recomendada)** marca la opción que propongo.

## Plan

- [x] Fijar las fronteras de los módulos backend nuevos y su fachada pública (`services.py` por módulo)
- [x] Definir el protocolo `ChannelAdapter` y el registro de adaptadores
- [x] Definir el motor de contratos (entrada, lookups, precondiciones, acción) y su relación con `Correction`
- [x] Definir el pipeline de ingesta (autenticación → firma → idempotencia → shedding → cola → procesador por tipo → callback)
- [x] Definir los eventos WS aditivos (`alert`, `metrics`) y su difusión
- [x] Definir la estructura de la consola (rutas, estado de servidor, componentes compartidos, tema)
- [x] Definir el flujo `embed.js` → página iframe → widget (postMessage, tema y CSP)
- [x] Definir el módulo de analítica (dimensiones, hechos, ETL, API) y el helper de caché
- [x] Generar `components.md`
- [x] Generar `component-methods.md`
- [x] Generar `services.md`
- [x] Generar `component-dependency.md`
- [x] Generar el consolidado `application-design.md`
- [x] Validar completitud y consistencia (cada FR asignado a un componente; sin ciclos de dependencia)

## Decisiones ya resueltas por el contexto (sin pregunta)

| Tema | Decisión | Por qué |
|---|---|---|
| Nombre del módulo de canales | `apps/omnichannel` | `channels` choca con django-channels |
| Versión de la API nueva | `/api/v1/…`; la API actual sigue igual | P10 y A1-D12 |
| Rol "administrador" | `is_staff` o `Agent.is_supervisor`, igual que la permisión `SupervisorWrite` existente | consistencia; sin campos nuevos |
| DSL de precondiciones | Se reusa la de `integrations/rules.py`, ya validada por `schemas.validate_conditions` | un solo lenguaje de condiciones, ya probado |
| Iconos | `lucide-react` con imports por icono | A1-D8; tree-shaking |

---

## Question 1
¿Cómo se organizan los módulos backend nuevos?

A) Una app Django por dominio: `contracts`, `alerts`, `omnichannel`, `widgets` y `analytics`, más la ampliación de `integrations` (tokens, ingesta y callbacks). Cada una expone su `services.py` como fachada; las demás importan solo esa fachada. **(Recomendada)**
B) Todo dentro de `apps/integrations` (menos apps, más acoplamiento)
C) Other (please describe after [Answer]: tag below)

[Answer]: A (recomendada — "todas las recomendadas")

## Question 2
¿Cómo se comunican los módulos (p. ej., un contrato fallido debe generar una alerta y un mensaje entrante de WhatsApp debe crear una conversación)?

A) Llamadas directas a la fachada del módulo destino, dentro de la transacción o con `on_commit`. Las dependencias son unidireccionales: `alerts` es una hoja sin dependencias y `conversations` no conoce a `omnichannel`. La salida por canal se resuelve con un hook registrado por `omnichannel` al arrancar. **(Recomendada)**
B) Señales de Django (`post_save` o señales propias) entre módulos
C) Bus de eventos interno propio (publish/subscribe en memoria más Celery)
D) Other (please describe after [Answer]: tag below)

[Answer]: A (recomendada — "todas las recomendadas")

## Question 3
¿Dónde se sirve la página que va dentro del iframe (la que necesita `frame-ancestors` por clave)?

A) Django sirve una página mínima en `/embed/frame/<public_key>/`, con la cabecera CSP calculada según la clave, que carga los assets del widget desde `WIDGET_ASSET_BASE` (local: Vite :5173; producción: nginx o CDN). `embed.js` también lo sirve Django, con caché. **(Recomendada)**
B) nginx sirve el widget y consulta la configuración por `auth_request` para fijar la CSP (más complejo y no se puede probar en local sin Docker)
C) Other (please describe after [Answer]: tag below)

[Answer]: A (recomendada — "todas las recomendadas")

## Question 4
¿Qué librerías usa la consola para rutas y estado de servidor (presupuesto ≤ 250 KB gzip)?

A) `react-router-dom` v6 (rutas y lazy loading) más `@tanstack/react-query` v5 (caché por clave, revalidación, reintentos con backoff). Unos 25 KB gzip en total. **(Recomendada)**
B) Router propio mínimo (hash) más un hook de caché propio (0 KB extra, más código que mantener)
C) Other (please describe after [Answer]: tag below)

[Answer]: A (recomendada — "todas las recomendadas")

## Question 5
¿Cómo se construye el estilo futurista de la consola?

A) Tokens de diseño en variables CSS (tema oscuro con neón cian/violeta, superficies glass y modo claro opcional), CSS Modules por componente y un pequeño kit propio de UI (Button, Card, Badge, Table, Drawer, Toast). Sin framework CSS. **(Recomendada)**
B) Tailwind CSS más componentes propios
C) Una librería de componentes (Mantine, Chakra, etc.); indica cuál
D) Other (please describe after [Answer]: tag below)

[Answer]: A (recomendada — "todas las recomendadas")

## Question 6
¿Con qué se dibujan las gráficas del dashboard (series temporales, barras y KPIs)?

A) Componentes SVG propios y ligeros (sparkline, área y barras), accesibles y sin dependencias. Basta para KPIs y series simples. **(Recomendada)**
B) `uPlot` (~45 KB, muy rápido con miles de puntos)
C) `Recharts` (~100 KB, más funciones y más peso)
D) Other (please describe after [Answer]: tag below)

[Answer]: A (recomendada — "todas las recomendadas")

## Question 7
¿Cómo se virtualizan las listas largas (conversaciones, alertas, validaciones)?

A) Hook propio de ventana fija (`useVirtualList`, altura de fila constante; unas 60 líneas, probado con Vitest) **(Recomendada)**
B) `@tanstack/react-virtual` (~5 KB; admite alturas variables)
C) Other (please describe after [Answer]: tag below)

[Answer]: A (recomendada — "todas las recomendadas")

## Question 8
¿Cómo se procesan los pedidos entrantes en Celery?

A) Una tarea `process_inbound(request_id)` que despacha a un procesador por `type`, según un registro de handlers: `conversation.open`, `contract.validate`, `contract.execute`, `note.create` y `alert.raise`. Para añadir un tipo se registra un handler nuevo. El cuerpo va en `run_resilient` y el callback es una tarea aparte (`deliver_callback`) con sus propios reintentos. **(Recomendada)**
B) Una tarea por tipo, encolada directamente desde la vista
C) Other (please describe after [Answer]: tag below)

[Answer]: A (recomendada — "todas las recomendadas")

## Question 9
¿Qué cola de Celery usan las tareas nuevas?

A) Colas separadas: `ingest` (pedidos entrantes y canales), `callbacks` (salientes a terceros y Slack) y `analytics` (ETL). Así un tercero lento no bloquea el chat. En local todo corre en modo eager. **(Recomendada)**
B) La cola por defecto para todo
C) Other (please describe after [Answer]: tag below)

[Answer]: A (recomendada — "todas las recomendadas")
