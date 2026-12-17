# Visión General de Negocio — wuala-support

## Diagrama de Contexto de Negocio

```mermaid
flowchart LR
  WU[Wualer / cliente] -->|chat| WS[Wuala Support]
  AG[Agente de soporte N1-N3] -->|panel| WS
  SUP[Supervisor] -->|admin: reglas y artículos| WS
  WS -->|consulta y corrige vía OpenAPI| API[API Wuala]
  WS -->|redacta respuestas opcional| LLM[Proveedor IA]
```

Alternativa en texto: el wualer chatea con Wuala Support; los agentes atienden desde un panel; los supervisores mantienen las reglas y los artículos; el sistema consulta y corrige pedidos en la API de Wuala y, de forma opcional, usa un LLM para redactar respuestas.

## Descripción de Negocio
- **Descripción**: plataforma propia de soporte que reemplaza a Zendesk. Un bot resuelve el "nivel 1" (menú de 5 categorías, base de conocimiento y correcciones operativas automáticas sobre pedidos validadas con reglas). Si no lo resuelve, escala el caso a agentes humanos con asignación automática en tiempo real.
- **Transacciones de negocio**:
  1. **Abrir caso** desde el widget (sesión anónima con nombre/email/teléfono/ID wualer).
  2. **Navegar el menú del bot** (categoría → tema).
  3. **Responder un tema informativo** con un artículo de la base de conocimiento (con o sin IA).
  4. **Ejecutar una operación sobre un pedido**: cancelar, cambiar franja, finalizar/actualizar fechas. Se consultan los hechos en Wuala, se evalúan las reglas y se corrige, se propone, se responde, se redirige o se escala.
  5. **Aprobar o rechazar una corrección propuesta** (agente asignado o supervisor).
  6. **Escalar a humano** (el cliente lo pide, o hubo dos "no se solucionó").
  7. **Asignar automáticamente** según nivel, categoría, carga y `max_concurrent`.
  8. **Conversar agente–cliente** en tiempo real, con notas internas.
  9. **Transferir** el caso a otro agente o nivel.
  10. **Resolver y encuesta CSAT** (1 a 5).
  11. **Cierre por inactividad** y **reencolado de casos de agentes desconectados**.
  12. **Métricas del día** (abiertos, resueltos, resueltos por el bot, escalados, espera promedio, CSAT).
- **Diccionario de negocio**:
  - **Wualer**: usuario/cliente de Wuala que abre el caso.
  - **Caso / Conversación**: unidad de soporte, con estados `bot → queued → assigned → resolved → closed`.
  - **Categoría (Opción 1-5)**: Técnica, Operativa, Legal, Financiera, Información.
  - **Tema**: subopción de una categoría; puede ser informativo (`kb`) u operativo (`op_*`).
  - **Hecho (fact)**: dato consultado en Wuala (p. ej. `order`, `grilla`) que se usa para evaluar las reglas.
  - **Regla de corrección**: condición → acción (`api`, `reply`, `redirect`, `escalate`), con aprobación opcional.
  - **Corrección**: registro auditable de una llamada de escritura a la API de Wuala.
  - **Grilla**: sistema de Wuala que indica si el wualer ya gestionó el pedido.
  - **Franja**: ventana horaria de entrega (mañana, tarde o noche).
  - **Nivel de agente**: N1-N3; el escalamiento por defecto va a N3.

## Descripciones de Negocio por Componente
### Backend (Django)
- **Propósito**: núcleo de negocio; motor del bot, cola humana, reglas, integraciones, API y WebSocket.
- **Responsabilidades**: estado de los casos, asignación, auditoría, correcciones, métricas.

### Widget del cliente (React)
- **Propósito**: canal de entrada del wualer, embebible o en página completa.
- **Responsabilidades**: iniciar la sesión, chatear con botones de respuesta rápida, reintentar mensajes y mantener la reconexión.

### Panel de agentes (React)
- **Propósito**: herramienta de trabajo de los agentes.
- **Responsabilidades**: bandeja (mis casos y cola), conversación, contexto del cliente, línea de tiempo, aprobar correcciones, transferir, resolver y ver estadísticas.

### SDK de soporte (TypeScript)
- **Propósito**: cliente WebSocket y tipos compartidos por ambas apps.
