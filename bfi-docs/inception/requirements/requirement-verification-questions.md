# Preguntas de verificación de requisitos — wuala-support

Hola Harold. Responde escribiendo la letra después de cada `[Answer]:`. Puedes elegir varias letras donde se indica, y en cualquier pregunta puedes escribir tu propia respuesta.

> ⚡ **Atajo**: si en la **Pregunta 0** respondes `A`, tomo todas las recomendaciones (marcadas con ⭐) y solo tendrás que responder las preguntas en las que quieras algo distinto.

---

## Question 0
¿Aceptas todas las recomendaciones marcadas con ⭐?

A) Sí, usa las recomendaciones ⭐ en todo lo que deje sin responder
B) No, responderé cada pregunta
X) Other (please describe after [Answer]: tag below)

[Answer]: a

---

# Parte 1 — Alcance y validación

## Question 1
¿Qué significa "que funcione" para la validación local? (En este equipo no hay Docker, Redis ni RabbitMQ.)

A) ⭐ Que el sistema completo arranque en local **sin Docker** (backend ASGI + widget + panel con SQLite, canales en memoria y Celery síncrono) y que yo valide los flujos de punta a punta en ese entorno
B) Lo anterior **y además** dejar el `docker-compose` verificado. No puedo ejecutarlo aquí, así que solo validaría su sintaxis y configuración
C) Solo los tests automáticos, sin levantar la aplicación
X) Other (please describe after [Answer]: tag below)

[Answer]: a

## Question 2
¿Qué hallazgos de la ingeniería inversa corrijo? (Detalle en `bfi-docs/inception/reverse-engineering/code-quality-assessment.md`.)

A) Solo los 3 altos 🔴 (casos atascados, doble ejecución en Wuala, arranque local)
B) ⭐ Altos 🔴 + medios 🟠 (más valores por defecto inseguros, entradas que dan 500, validación del JSON de las reglas y cierre de clientes HTTP)
C) Los 13: altos, medios y bajos (más dependencias fijadas, linter/CI, tests de frontend, `dump.rdb`, `resume_token` y readiness)
X) Other (please describe after [Answer]: tag below)

[Answer]: b

## Question 3
¿Qué nivel de validación funcional quieres como evidencia?

A) Tests automáticos del backend + typecheck/build del frontend
B) ⭐ Lo anterior + una **prueba de humo de punta a punta automatizada**: levanto el backend real y un script actúa como cliente (widget) y como agente (panel) por WebSocket, y recorre los flujos clave (informativo, cancelación automática, corrección con aprobación, escalamiento, transferencia, resolución y CSAT)
C) Lo anterior + **E2E en el navegador** con Playwright sobre las dos SPAs (hay que descargar navegadores, ~300 MB)
X) Other (please describe after [Answer]: tag below)

[Answer]: a

## Question 4
Si una tarea de IA o de integración falla o se queda colgada, ¿qué debe pasar con el caso?

A) ⭐ Reintentar automáticamente (hasta 2 veces con backoff). Si aun así falla, **escalar a un humano** con el motivo, y que un barrido periódico escale cualquier caso que lleve **más de 2 minutos** esperando
B) Igual que A, pero con un umbral distinto para el barrido (indica los minutos después de [Answer]:)
C) No reintentar: escalar a un humano de inmediato al primer fallo
X) Other (please describe after [Answer]: tag below)

[Answer]: b

## Question 5
¿Cómo deben quedar los valores por defecto de configuración (`settings.py`)?

A) ⭐ **Seguros por defecto** (`DEBUG=False`, sin `ALLOWED_HOSTS=*`, `SECRET_KEY` obligatoria fuera de desarrollo, cookies seguras y HSTS en producción) + un **perfil de desarrollo explícito** (`.env.local` / `make dev`) que active los valores cómodos para trabajar en local
B) Mantener los valores por defecto de desarrollo actuales y solo documentar las variables de producción
X) Other (please describe after [Answer]: tag below)

[Answer]: a

## Question 6
¿Cómo fijo las dependencias de Python?

A) ⭐ Rangos acotados en `requirements.in` + **archivo de bloqueo** `requirements.txt` con versiones exactas (pip-tools)
B) Solo acotar los rangos (`>=x,<y`), sin archivo de bloqueo
C) Dejarlas como están
X) Other (please describe after [Answer]: tag below)

[Answer]: a

## Question 7
Linter, formateador e integración continua (CI). El origen de BFI está en GitLab (ihungo).

A) ⭐ `ruff` (lint + formato) en el backend, `eslint` + `prettier` en el frontend, y un pipeline **GitLab CI** (`.gitlab-ci.yml`) que corra lint, tests y build
B) Igual, pero con **GitHub Actions**
C) Solo linter y formateador locales (con `make lint`), sin CI
D) Nada de esto por ahora
X) Other (please describe after [Answer]: tag below)

[Answer]: a

## Question 8
¿Añado tests al frontend? Hoy no tiene ninguno.

A) ⭐ Sí, con **Vitest** para la lógica sin interfaz: SDK (`mergeMessages`, `SupportSocket` con un WebSocket falso) y reducer del panel (`store.ts`)
B) Sí, Vitest + tests de componentes React (Testing Library)
C) No
X) Other (please describe after [Answer]: tag below)

[Answer]: a

## Question 9
`wuala-support/` **no es un repositorio git**. ¿Lo inicializo para que cada cambio quede trazable y se pueda revertir?

A) ⭐ Sí: `git init`, un commit inicial con el código **tal como está hoy** y luego commits por bloque de cambios (sin push a ningún remoto)
B) No, trabaja sobre los archivos sin control de versiones
X) Other (please describe after [Answer]: tag below)

[Answer]: b

## Question 10
¿Hay alguna restricción de negocio o algún cambio de comportamiento que **no** deba hacer? Por ejemplo: no cambiar textos del bot, no tocar el modelo de datos ni las migraciones, mantener el protocolo WebSocket compatible.

A) ⭐ Mantener compatibles el **protocolo WS, la API REST y los textos del bot**; solo se permiten migraciones **aditivas** (nada destructivo)
B) Puedes cambiar lo que haga falta, aunque rompa compatibilidad
X) Other (please describe after [Answer]: tag below)

[Answer]: a

---

# Parte 2 — Extensiones de reglas BFI

Cada extensión activada se aplica como **restricción bloqueante y verificable**. No se incluye la extensión de topología de proyecto porque solo aplica a proyectos nuevos.

## Question: Security Extensions
Should security extension rules be enforced for this project?

A) ⭐ Yes — enforce all SECURITY rules as blocking constraints (recommended for production-grade applications)
B) No — skip all SECURITY rules (suitable for PoCs, prototypes, and experimental projects)
C) Other (please describe after [Answer]: tag below)

[Answer]: a

## Question: Extensión Django + DRF
¿Qué capas de reglas Django/DRF deben aplicarse como restricciones bloqueantes en este proyecto? (puedes elegir varias letras)
A) Arquitectura y estructura — módulos por dominio, nivel por módulo (0/1/2) y layout canónico, estructura `src/` canónica, capa api/ aislada; modularidad por paquetes con fachada (DJ-ARCH-06/10)
B) Contratos API / DRF — vistas por verbo, serializers explícitos, envelope de error, paginación, versionado
C) Seguridad y configuración — config por entorno (sin exec), SECRET_KEY/DEBUG/ALLOWED_HOSTS, DRF/JWT cargado, permisos, webhooks firmados, healthchecks sin shell
D) Async / Celery — encolar tras commit, fuera del serializer, idempotencia, reintentos, dependencias sin conflicto
E) Modelado de datos — evitar god model, defaults callable, sin campos duplicados, índices/constraints
F) Todas (recomendado para servicios Django nuevos)
G) Ninguna — omitir esta extensión

> ⭐ Recomendación: **C, D, E**. Atacan los hallazgos directamente. La A (reestructurar a `src/` y capas) y la B (envelope y versionado de la API) obligarían a reorganizar el código y romperían la compatibilidad pedida en la Pregunta 10.

[Answer]: 

## Question: Extensión Async Integration (patrón cola/worker)
¿Qué capas de reglas de integración asíncrona deben aplicarse como restricciones bloqueantes en este proyecto? (puedes elegir varias letras)
A) Encolado y desacople — patrón cola/worker (solo si está justificado): el request no llama a terceros en línea; encola con clave de correlación
B) Worker y reutilización — procesador fuera de proceso, desplegable aparte, reutiliza casos de uso
C) Idempotencia y resiliencia — idempotencia por correlación, reintentos con backoff, DLQ, aislamiento
D) Auditoría y reproceso — auditoría persistente por notificación, reproceso operable, observabilidad
E) Estado y mensajería externos — broker/cola y almacén de resultados como servicios externos
F) Todas (recomendado para middleware de integración desacoplado)
G) Ninguna — omitir esta extensión

> ⭐ Recomendación: **C**. El hallazgo de doble ejecución es justo idempotencia y reintentos. A, B, D y E ya se cumplen en gran parte con Celery + RabbitMQ.

[Answer]: 

## Question: Extensión Integraciones
¿Qué capas de reglas de integración deben aplicarse como restricciones bloqueantes en este proyecto? (puedes elegir varias letras)
A) Webhooks entrantes — firma/HMAC, idempotencia, async
B) Salida hacia terceros — rate limiting, retries, aislamiento de fallos
C) Payloads y mapeo — estructura, anticorruption layer, versionado
D) Todas (recomendado para servicios con integraciones externas)
E) Ninguna — omitir esta extensión

> ⭐ Recomendación: **B**. Son las llamadas salientes a la API de Wuala y al LLM. No hay webhooks entrantes.

[Answer]: 

## Question: Extensión Containerización y scripts de operación
¿Qué capas de reglas de Docker/operación deben aplicarse como restricciones bloqueantes en este proyecto? (puedes elegir varias letras)
A) Containerización — perfiles de compose, puertos parametrizables, montajes que no ocultan artefactos, no-root, healthcheck real y arranque ordenado, imagen multi-stage con base pineada y contexto de build limpio
B) Scripts de operación — bootstrap seguro de `.env`, espera activa de healthcheck con diagnóstico, robustez de shell, tareas de arranque idempotentes, diagnóstico por integración externa
C) Despliegue como artefacto — imagen publicada en registry, build-once/promoción, versión trazable, historial y rollback, guardarraíles (lock, guarda de host, verificación de tag) — **proporcional**: solo con driver (multi-host, criticidad prod, rollback)
D) Estructura de salida (Layout) — layout canónico de la carpeta de infra, entornos aislados, contrato único del script de operación (`deploy.sh`: deploy/restart/stop/logs/migrate/status, `OPS-01`), config runtime vs build, doc operativa — **por defecto ON** (desactivar exige driver registrado en audit.md)
E) Todas (recomendado)
F) Ninguna — omitir esta extensión

> ⭐ Recomendación: **F (Ninguna)** si en la Pregunta 1 eliges A, porque Docker no se puede ejecutar en este equipo y las reglas exigen verificar el arranque real. Si eliges B en la Pregunta 1, recomiendo **A**.

[Answer]: 

## Question: Extensión Frontend
¿Qué capas de reglas para construir el frontend deben aplicarse como restricciones bloqueantes en este proyecto? (puedes elegir varias letras)
A) Arquitectura modular — Clean Architecture vertical (domain/data/presentation), mapper como frontera DTO↔Entity; **proporcional**: ligera por defecto, completa solo si la complejidad lo justifica
B) Stack y gestión de estado — server state vs UI state, caché por query key, framework según requisito, PWA, auth/RBAC declarativo
C) Calidad y testing — testing por capa, comportamiento sobre implementación, E2E por rol, design system en aislamiento
D) Documentación JSDoc — documentar el porqué no el qué, cobertura por elemento, formato por capa
E) Todas (recomendado)
F) Ninguna — omitir esta extensión

> ⭐ Recomendación: **C**, alineada con la Pregunta 8. A y B implican reescribir las SPAs, algo desproporcionado para este alcance.

[Answer]: 

## Question: Property-Based Testing Extension
Should property-based testing (PBT) rules be enforced for this project?

A) Yes — enforce all PBT rules as blocking constraints (recommended for projects with business logic, data transformations, serialization, or stateful components)
B) Partial — enforce PBT rules only for pure functions and serialization round-trips (suitable for projects with limited algorithmic complexity)
C) No — skip all PBT rules (suitable for simple CRUD applications, UI-only projects, or thin integration layers with no significant business logic)
D) Other (please describe after [Answer]: tag below)

> ⭐ Recomendación: **B**. Las funciones puras `render`, `condition_ok`, `lookup`, `normalize`, `_match_option` y `mergeMessages` se prestan muy bien a propiedades.

[Answer]: 

## Question: Extensión Agentes de IA
¿Qué capas de reglas para construir agentes de IA deben aplicarse como restricciones bloqueantes en este proyecto? (puedes elegir varias letras)
A) Arquitectura del agente — bucle con topes, orquestación, modelo intercambiable, contexto/memoria
B) Tools y guardrails — schema/idempotencia/riesgo, anti-inyección, humano en el lazo
C) Despliegue y resiliencia — topología async/cola, estado externo, FinOps/topes de coste
D) Observabilidad y evaluación — trazas por trace_id, eval set en CI, evaluación online, despliegue progresivo
E) Todas (recomendado para servicios con agentes en producción)
F) Ninguna — omitir esta extensión

> ⭐ Recomendación: **F (Ninguna)**. La IA es una llamada opcional de redacción (sin herramientas ni bucle de agente) y está desactivada por defecto (`AI_PROVIDER=kb`).

[Answer]: 

## Question: Extensión Torre y Arquitectura de Agentes
¿Qué capas de reglas para la plataforma y operación de agentes en producción deben aplicarse como restricciones bloqueantes en este proyecto? (puedes elegir varias letras)
A) Arquitectura de plataforma y planos — separación control/datos/runtime, runtime gestionado, topología y portabilidad
B) Memoria y estado como servicio — backends externos (KV/vector/grafo), ciclo de vida, aislamiento por tenant
C) Torre de control — observabilidad de flota (OpenTelemetry), FinOps, evaluación continua, despliegue progresivo
D) Seguridad y gobernanza — guardrails por capas, anti prompt-injection, tool-calling seguro, registro y ciclo de vida
E) Interoperabilidad y flota multi-agente — MCP/A2A, descubrimiento, orquestación y resiliencia de flota
F) Todas (recomendado para plataformas de agentes en producción)
G) Ninguna — omitir esta extensión

> ⭐ Recomendación: **G (Ninguna)**. No es una plataforma de agentes.

[Answer]: 

## Question: Extensión Frontend Agéntico (monorepo multi-superficie)
¿Qué capas de reglas para el monorepo frontend multi-superficie de un SaaS agéntico deben aplicarse como restricciones bloqueantes? (puedes elegir varias letras)
A) Monorepo y modulación — Turborepo/workspaces, apps/packages/tooling, caché incremental; **solo si está justificado** (2+ superficies): una sola superficie → app única vía `frontend`
B) Superficies y rendimiento — widget ligero con Shadow DOM, SSR admin/portal, SPA analytics, CDN edge
C) Multi-tenancy y resiliencia — aislamiento por tenant, feature flags, containers stateless
D) Observabilidad frontend↔backend — Sentry con contexto tenant/usuario, OpenTelemetry, Web Vitals
E) Todas (recomendado para SaaS agéntico en producción)
F) Ninguna — omitir esta extensión

> ⭐ Recomendación: **F (Ninguna)**. El monorepo ya existe con npm workspaces; Shadow DOM, multi-tenancy y Sentry quedan fuera de este alcance.

[Answer]: 

## Question: Extensión Responsive (frontend web)
¿Qué capas de reglas responsive deben aplicarse como restricciones bloqueantes en este proyecto? (puedes elegir varias letras)
A) Escala y estrategia mobile-first — escala de breakpoints única, mobile-first (min-width), sincronía CSS↔JS
B) Layout y tipografía fluidos — grid auto-fit/minmax y flex-wrap, container queries, tipografía con clamp()
C) Imágenes y media sin layout shift — srcset/sizes o componente del framework, aspect-ratio + lazy loading
D) Detección en JS y validación — CSS-first, matchMedia (no innerWidth+resize), higiene de media queries, validación en bordes de breakpoint
E) Todas (recomendado)
F) Ninguna — omitir esta extensión

> ⭐ Recomendación: **F (Ninguna)**. El objetivo es que funcione y sea robusto, no rediseñar la interfaz.

[Answer]: 

## Question: Extensión Comportamiento PWA (Progressive Web App)
¿Qué capas de reglas PWA deben aplicarse como restricciones bloqueantes en este proyecto? (puedes elegir varias letras)
A) Instalabilidad y manifest — Web App Manifest completo, iconos 192/512/maskable, theme/viewport, prerrequisitos de instalabilidad reales
B) Service Worker y caché — ciclo de vida install/activate/fetch, estrategias por tipo de recurso, App Shell seguro, versionado de caché, página offline
C) Actualización e instalación — flujo de update con prompt (sin skipWaiting ciego), prompt de instalación propio, auditoría Lighthouse
D) Todas (recomendado)
E) Ninguna — omitir esta extensión

> ⭐ Recomendación: **E (Ninguna)**.

[Answer]: 

## Question: Extensión BFF (API hospedada en el frontend)
¿Qué capas de reglas para la API/BFF hospedada en el frontend deben aplicarse como restricciones bloqueantes en este proyecto? (puedes elegir varias letras)
A) Estructura y frontera — route handler delgado, lógica en server-only, import dinámico, frontera server↔cliente
B) Contrato y errores — contrato HTTP estable y tipado para migración, validación de entrada, mapeo de errores
C) Seguridad y gating — auth por tipo de llamador documentada, feature-gating 501 sin mock silencioso
D) Testing — test del route handler (auth, body inválido, camino feliz) co-ubicado
E) Todas (recomendado)
F) Ninguna — omitir esta extensión

> ⭐ Recomendación: **F (Ninguna)**. Son SPAs puras contra un backend real; no hay BFF.

[Answer]: 

## Question: Extensión FastAPI/async
¿Qué capas de reglas FastAPI/async deben aplicarse como restricciones bloqueantes en este proyecto? (puedes elegir varias letras)
A) Arquitectura hexagonal proporcional — separación de capas siempre; puertos/adapters, DI, contrato base de casos de uso y taxonomía solo si un driver lo justifica (con driver, bajar a la forma ligera es un downgrade que exige decisión explícita auditada)
B) Async I/O y resiliencia — event loop, httpx, scheduler, errores, WebSockets
C) Contratos de API — Pydantic v2, formato de error, versionado, paginación
D) Modelado por capas y mappers — 3 representaciones (DTO/Entidad/Persistencia), mappers explícitos, identidad en dominio
E) Segregación comando/consulta (CQRS) — solo si está justificada: separación ligera por defecto, almacenes/repos separados bajo demanda
F) Consola operativa (Admin) — adaptador delgado sobre SQLAdmin; reproceso vía casos de uso + puerto de cola; solo si el proyecto necesita una consola de operación
G) Todas (recomendado para servicios FastAPI nuevos)
H) Ninguna — omitir esta extensión

> ⭐ Recomendación: **H (Ninguna)**. El backend es Django, no FastAPI. Si eliges H, se omite también la pregunta de perfil FastAPI.

[Answer]: 

## Question: Extensión Pipelines de datos (ETL/ELT)
¿Qué capas de reglas de data pipeline deben aplicarse como restricciones bloqueantes en este proyecto? (puedes elegir varias letras)
A) Orquestación y tareas — tareas idempotentes, DAG declarativo con parseo barato, reintentos con backoff y fallo visible
B) Contratos de datos y esquema — validación de esquema en el borde, evolución compatible, contrato explícito entre etapas
C) Calidad y pruebas — checks con umbral y severidad (nulos/unicidad/rangos/frescura), cuarentena de datos malos, tests con datos sintéticos
D) Idempotencia de carga, incremental y backfill — upsert/overwrite por partición, watermark + late-arriving data, backfill reproducible y acotado
E) Observabilidad y linaje — metadatos de corrida, SLA de frescura con alerta, linaje entre datasets
F) Todas (recomendado)
G) Ninguna — omitir esta extensión

> ⭐ Recomendación: **G (Ninguna)**.

[Answer]: 

## Question: Extensión MCP server
¿Qué capas de reglas MCP deben aplicarse como restricciones bloqueantes en este proyecto? (puedes elegir varias letras)
A) Servidor y ciclo de vida — JSON-RPC 2.0, initialize, negociación de versión y capabilities
B) Tools y contratos — esquemas, validación, errores, anotaciones, list_changed
C) Cliente MCP — consumo de servers externos (handshake, timeouts, aislamiento)
D) Auth, tenancy y consentimiento — autenticación, OAuth 2.1, scoping por tenant
E) Resources — exposición de contexto/datos por URI (read, templates, subscribe)
F) Prompts — plantillas de mensajes con argumentos y contenido tipado
G) Transportes — stdio y Streamable HTTP (sesión, headers, resumibilidad, seguridad)
H) Utilidades y notificaciones — paginación, progreso, cancelación, logging, completion, ping
I) Capacidades iniciadas por el servidor — sampling, roots, elicitation
J) Todas (recomendado para un servidor MCP conforme a la especificación completa)
K) Ninguna — omitir esta extensión

> ⭐ Recomendación: **K (Ninguna)**.

[Answer]: 

## Question: Extensión Generación de Manuales de Usuario
¿Qué capas de reglas para generar el Manual de Usuario en PDF deben aplicarse como restricciones bloqueantes en este proyecto? (puedes elegir varias letras)
A) Identidad y extracción de marca — color/logo/nombre/versión del proyecto real, derivación de tonos
B) Estructura y sistema de diseño fijo — Inter + escala, portada/TOC/secciones, componentes, saltos de página
C) Capturas y pipeline a PDF — motor headless, proporción natural, datos de prueba, render con fuentes listas, registro de cobertura del manual
D) Contenido y redacción — estilo, callouts correctos, accesibilidad, checklist de validación
E) Manual de sistema/arquitectura — C4 (contexto y contenedores) + modelo 4+1 + ADRs, en MD + PDF
F) Todas (recomendado)
G) Ninguna — omitir esta extensión

> ⭐ Recomendación: **G (Ninguna)** en esta iteración. Se puede generar después con `/bfi-manual`.

[Answer]: 
