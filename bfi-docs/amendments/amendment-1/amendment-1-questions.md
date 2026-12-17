# Amendment 1: plataforma de integración, omnicanal y consola

**Clasificación (MANT-01)**: cambio de alcance. Altera P1 (validación local sin Postgres), P3 (alcance de pruebas) y P10 (compatibilidad), y añade módulos nuevos.
**Estado**: preguntas pendientes de respuesta.
**Instrucciones**: escribe la letra elegida después de cada `[Answer]:`. Cuando termines, escribe "listo" en el chat. Las opciones marcadas **(Recomendada)** son las que propongo si no tienes preferencia.

---

## Resumen del pedido (como lo entendí)

| # | Bloque | Qué incluye |
|---|---|---|
| B1 | Validación por contrato con Wuala | Endpoints y documentación para que wuala-support consulte a Wuala y valide casos de uso (cancelación, cambio de disponibilidad, etc.) contra contratos definidos antes de ejecutar |
| B2 | Resiliencia y alertas | Backoff con jitter ("fluctuación"), alertas operativas, tolerancia a latencia alta y saturación |
| B3 | Entradas externas | Webhook de entrada autenticado con token Bearer por integración (Slack, Wuala, cualquier herramienta) |
| B4 | Omnicanalidad | Adaptadores de canal: iframe/web, WhatsApp, Facebook Messenger, etc. |
| B5 | Iframe editable e instalable | Configurador visual del chat y snippet `<script>` instalable en cualquier página |
| B6 | Consola / dashboard | Panel principal que reúne todas las herramientas, con estilo futurista, iconografía y alto rendimiento |
| B7 | Datos | Postgres con modelo en estrella para analítica, más caché |
| B8 | Entregables de documentación | Diagramas de acciones, WebSocket (JS) y agentes (Python); documentación de endpoints |

El pedido equivale a varias unidades de trabajo. Las preguntas definen el contrato, la seguridad, el orden y el alcance de la primera entrega.

---

## Question 1
¿Cómo se define el "contrato" de validación con Wuala?

A) wuala-support define cada contrato como JSON Schema versionado más reglas de precondición (p. ej. "cancelación: la reserva existe, está activa y faltan más de 24 h"). Antes de ejecutar, consulta en Wuala los datos reales por OpenAPI (lecturas) y valida localmente. Wuala no necesita cambios. **(Recomendada)**
B) Wuala expone un endpoint `POST /contracts/{caso}/validate` que nosotros definimos y documentamos (Wuala lo implementa); wuala-support solo lo invoca
C) Ambas: validación local primero y, si el contrato lo marca, confirmación remota en Wuala
D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2
¿Qué casos de uso entran en la primera entrega del catálogo de contratos?

A) Cancelación de reserva y cambio de disponibilidad, más el mecanismo genérico para añadir otros por configuración (sin código) **(Recomendada)**
B) Solo el mecanismo genérico, sin casos precargados
C) Una lista más amplia (escríbela después de `[Answer]:`)
D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 3
¿Cómo se autentican los sistemas externos (Slack, Wuala, otras herramientas) en el webhook de entrada?

A) Token Bearer por integración, creado en la consola. Solo se guarda su hash, admite alcances (scopes), expiración y revocación, y se ve completo una sola vez. Además, firma HMAC opcional del cuerpo y protección contra repetición (timestamp más nonce). **(Recomendada)**
B) Solo token Bearer por integración (sin HMAC)
C) Bearer más verificación nativa de cada proveedor (firma de Slack, `X-Hub-Signature-256` de Meta) cuando aplique
D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 4
¿Qué hace el sistema con un pedido entrante por webhook?

A) Lo acepta con 202 y un id idempotente (`Idempotency-Key`), lo encola y lo procesa según su tipo: abrir conversación, ejecutar una validación por contrato o crear una nota o alerta. El resultado se consulta por GET o se notifica a la URL de callback de la integración. **(Recomendada)**
B) Procesamiento síncrono con respuesta inmediata (más simple, pero no tolera la latencia de Wuala)
C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 5
¿Por qué canales salen las alertas (circuito abierto, cola saturada, casos atascados, contrato fallido)?

A) Centro de alertas en la consola en tiempo real (WS), más webhook saliente a Slack y deduplicación con ventana de silencio **(Recomendada)**
B) Solo centro de alertas en la consola
C) Consola + Slack + correo electrónico
D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 6
¿Cómo se implementa la omnicanalidad (WhatsApp, Facebook, etc.)?

A) Capa de adaptadores de canal con interfaz única (entrada normalizada a mensaje interno y salida por canal). Web/iframe queda funcional y completo; WhatsApp Cloud API y Messenger quedan implementados contra su API oficial, verificación de firma incluida, y se prueban con un transporte simulado. La activación real requiere tus credenciales de Meta. **(Recomendada)**
B) Solo la interfaz de adaptadores y el canal iframe; WhatsApp y Facebook en una entrega posterior
C) Usar un agregador (Twilio, 360dialog, etc.); indica cuál
D) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 7
¿Cómo se instala y edita el chat por iframe?

A) Snippet de una línea (`<script src=".../embed.js" data-widget="ID">`) que inyecta un iframe aislado con burbuja flotante. En la consola hay un editor visual con vista previa en vivo (colores, textos, posición, avatar, saludo, canales visibles) y una lista de dominios permitidos (CSP `frame-ancestors` dinámico). Cada configuración se versiona. **(Recomendada)**
B) Solo un iframe directo (`<iframe src=...>`) con parámetros en la URL
C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 8
¿Dónde vive el dashboard principal?

A) Se evoluciona `apps/agent-desk` a una "consola" con navegación lateral e iconos: Inicio (métricas en vivo), Conversaciones, Integraciones y tokens, Contratos, Canales, Editor de widget, Alertas y Base de conocimiento. Rediseño futurista (oscuro, neón y glass) con `lucide-react`, listas virtualizadas y carga diferida por ruta **(Recomendada)**
B) Una SPA nueva `apps/console` separada; agent-desk queda solo para atender chats
C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 9
¿Qué significa "Postgres en sistema estrella por la transaccionalidad"?

A) Postgres como base transaccional (OLTP normalizada, ACID, `select_for_update`, índices) más un esquema estrella de analítica (`fact_conversation`, `fact_message`, `fact_contract_validation`, con dimensiones de fecha, canal, agente, tema e integración) alimentado por tarea incremental. El dashboard lee del esquema estrella. **(Recomendada)**
B) Solo Postgres OLTP bien indexado, sin esquema estrella
C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 10
En este equipo no hay Postgres instalado (P1: validación local sin Docker). ¿Cómo se valida?

A) Mantener SQLite en local y CI con Postgres (el job ya existe). El esquema estrella se escribe con el ORM para que funcione en ambos. Consecuencia (CONSEQ): no podrás comprobar en local el comportamiento específico de Postgres (bloqueos y planes de consulta) sin instalar Postgres o Docker. **(Recomendada)**
B) Instalo Postgres 16 portable en local y valido contra él (sumará unos minutos de setup)
C) Other (please describe after [Answer]: tag below)

[Answer]: a

## Question 11
¿Qué metas de rendimiento y saturación fijamos (NFR)?

A) API p95 < 200 ms en lecturas cacheadas; ingreso por webhook < 50 ms (solo encola); 500 conexiones WS concurrentes por proceso; backoff exponencial con full jitter y tope; bulkhead por proveedor (límite de concurrencia); load shedding con 503 + `Retry-After` cuando la cola supera el umbral; caché con TTL y stampede protection **(Recomendada)**
B) Las mismas, más una prueba de carga automatizada (Locust) dentro de Build and Test
C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 12
¿Se mantiene la compatibilidad P10 (protocolo WS, API REST y textos del bot; migraciones solo aditivas)?

A) Sí: todo lo nuevo es aditivo; el widget actual y sus endpoints siguen funcionando **(Recomendada)**
B) No: se permite romper compatibilidad si mejora el diseño (indica qué)
C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 13
¿Cómo entrego los diagramas y la documentación de endpoints?

A) Mermaid dentro de `bfi-docs/`: diagramas de acciones (secuencia por caso de uso), WebSocket en JS (máquina de estados del cliente y reconexión), agentes en Python (Celery, bot y validador de contratos), arquitectura y modelo estrella. Además, OpenAPI 3.1 generado (drf-spectacular) con Swagger UI en `/api/docs/` y una guía de integración en Markdown **(Recomendada)**
B) Lo mismo, y además publicado como página web navegable
C) Other (please describe after [Answer]: tag below)

[Answer]: a

## Question 14
¿Cómo se secuencia la entrega? Es demasiado alcance para un solo paso seguro.

A) Por unidades, en este orden y con un ciclo de pruebas completo por unidad: U1 Plataforma de integración (tokens, webhook, contratos, backoff y alertas) → U2 Omnicanal + iframe instalable y editor → U3 Consola/dashboard futurista → U4 Esquema estrella + caché + documentación y diagramas. Se aprueba al final de cada unidad. **(Recomendada)**
B) Todo junto en una sola unidad y una sola aprobación final (más rápido, mayor riesgo)
C) Other (please describe after [Answer]: tag below)

[Answer]: A

---

## Change Request: amendment-1
**Timestamp**: 2026-12-17T01:54:47Z
**Request**: plataforma de integración con Wuala por contratos, webhooks Bearer, alertas, omnicanalidad, iframe instalable y editable, consola futurista, Postgres en estrella, caché y diagramas.
**Current State**: workflow completo (Operations placeholder, post-entrega).
**Impact Assessment**: nuevos módulos backend (`apps/channels_hub`, `apps/contracts`, `apps/alerts`, `apps/analytics`, tokens en `apps/integrations`) y rediseño de agent-desk y widget. P1, P3 y P10 se reevalúan. Se reabren Requirements Analysis, Application Design, Units Generation y Construction por unidad.
**User Confirmation**: (pendiente: respuestas de este archivo)
**Action Taken**: archivo de preguntas creado; ningún código modificado.
**Artifacts Affected**: `bfi-docs/amendments/amendment-1/`, `bfi-docs/bfi-state.md`, `bfi-docs/audit.md`
