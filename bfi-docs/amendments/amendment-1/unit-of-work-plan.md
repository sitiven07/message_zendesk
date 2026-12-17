# Plan de Units Generation: Amendment 1

**Entrada**: requisitos, plan de ejecución y Application Design aprobados. Las unidades y su orden ya se decidieron en A1-D14 (U1 → U2 → U3 → U4).
**Instrucciones**: responde cada `[Answer]:` y escribe "listo" en el chat. **Al escribir "listo" apruebas este plan** y paso a generar los artefactos.

## Plan
- [x] Definir U1 a U4: alcance, componentes, criterios de salida → `application-design/unit-of-work.md`
- [x] Matriz de dependencias entre unidades y contratos de integración → `application-design/unit-of-work-dependency.md`
- [x] Mapa de requisitos (FR/SEC/NFR) a unidades, en lugar de historias (User Stories = SKIP) → `application-design/unit-of-work-story-map.md`
- [x] Validar que cada requisito y cada componente C-01..C-15 pertenece a exactamente una unidad "dueña"

## Categorías evaluadas sin pregunta (con justificación)

| Categoría | Resolución |
|---|---|
| Agrupación | Fijada por A1-D14 y la trazabilidad de AD: cada unidad es una capacidad de negocio (integración, canales, consola, datos) |
| Dependencias | Fijadas por `component-dependency.md`: U2 depende de U1 (resilience, alertas, InboundRequest), U3 de U1 y U2 (API), U4 de todas (lectura) |
| Equipos | Un solo equipo (tú + Claude). No hay fronteras de propiedad que modelar |
| Despliegue | Un solo monolito modular, sin despliegue por unidad. Escala igual: los workers se separan por cola (AD-09), no por unidad |
| Organización del código | Brownfield: se mantiene la estructura actual (aplica solo a greenfield) |

---

## Question 1
La consola llega en U3, pero U1 y U2 crean funciones que se gestionan desde ella (tokens, contratos, canales, editor del widget). ¿Dónde se construyen esas pantallas?

A) U1 y U2 entregan backend, API v1, admin de Django y pruebas (pytest y smoke por API). Todas las pantallas de gestión, incluido el editor visual del widget, se construyen en U3 sobre la consola nueva, para no construirlas dos veces sobre el panel viejo. Al cerrar U1 y U2 se gestiona por el admin y por la API. **(Recomendada)**
B) Cada unidad entrega también sus pantallas dentro del panel actual, y U3 las migra a la consola
C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 2
Cada unidad se sube a `main`. ¿Cómo se trata una función a medio camino, por ejemplo canales WhatsApp sin consola?

A) `main` siempre queda funcional y verde. Lo nuevo es aditivo y está apagado por defecto donde corresponde: los canales Meta se activan solo si existen sus variables de entorno, y las alertas a Slack solo con `SLACK_ALERT_WEBHOOK_URL`. Sin un sistema de feature flags aparte. **(Recomendada)**
B) Feature flags configurables por entorno para cada módulo nuevo (`FEATURE_CONTRACTS`, `FEATURE_OMNICHANNEL`, …)
C) Other (please describe after [Answer]: tag below)

[Answer]: A

## Question 3
El Inicio de la consola (U3) muestra KPIs, pero el esquema estrella llega en U4. ¿Qué muestra U3?

A) En U3, el Inicio usa la API de estadísticas actual más los conteos en vivo (alertas abiertas, pedidos en cola), detrás de una interfaz `MetricsSource`. En U4 se cambia la fuente a `/api/v1/analytics` y se añaden las series temporales. **(Recomendada)**
B) Adelantar U4 antes que U3 (consola al final, ya con datos reales)
C) Other (please describe after [Answer]: tag below)

[Answer]: A
