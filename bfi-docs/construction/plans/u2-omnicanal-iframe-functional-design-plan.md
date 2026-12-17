# Plan de Functional Design: U2 Omnicanal e iframe instalable (amendment-1)

**Entrada**:
- `amendments/amendment-1/requirements.md`: FR-07 y FR-08, SEC-A1-04 y 05.
- `application-design/`: C-07, C-08, C-10, C-12, C-13 y C-14.
- `unit-of-work.md`: U2.
- Hereda las NFR y los patrones de U1: resilience, bulkhead, colas, alertas, caché y envelope v1.

**Instrucciones**: responde cada `[Answer]:` y escribe "listo" en el chat. **(Recomendada)** marca la opción que propongo. También vale "todas las recomendadas".

## Plan
- [x] Entidades: `Channel`, `WidgetConfig` (borrador y publicada), `ChannelEvent`/entrega saliente (materializado como `ChannelInbound` + `OutboundDelivery` + `WidgetVersion`), y los campos aditivos `Conversation.channel` y `external_thread_id` → `domain-entities.md`
- [x] Reglas de entrada por canal: verificación de Meta, firma, deduplicación, identidad del cliente, hilo de conversación y mensajes no textuales → `business-rules.md`
- [x] Reglas de salida: qué se envía, opciones del bot por canal, ventana de 24 h de WhatsApp, reintentos y fallos
- [x] Reglas del widget: versionado y publicación, orígenes permitidos, tema y textos permitidos, sesión con origen, identificación del visitante
- [x] Protocolo `embed.js` ↔ iframe (`postMessage`): mensajes, validación de origen y estados
- [x] Flujos con errores y casos límite: entrada WhatsApp/Messenger → bot → agente → salida; instalación y edición del widget → `business-logic-model.md`
- [x] Componentes de frontend del widget embebido y de `embed.js` → `frontend-components.md`
- [x] Validar contra la trazabilidad (FR-07, FR-08, SEC-A1-04, SEC-A1-05)

---

## Question 1
Un cliente escribe por WhatsApp o Messenger. ¿A qué conversación va su mensaje?

A) Hay como máximo **una conversación abierta** (bot, en cola o asignada) por canal e hilo externo (el teléfono en WhatsApp, el PSID en Messenger). Si existe, el mensaje se agrega ahí. Si la última está resuelta o cerrada:
   - y el mensaje llega dentro de la ventana de CSAT, se trata como respuesta a la calificación;
   - si no, se abre una conversación nueva.

   El `Customer` se reutiliza por canal y número. **(Recomendada)**

B) Siempre la misma conversación por cliente, que se reabre al escribir.
C) Other (please describe after [Answer]: tag below)

[Answer]: A ("todas las recomendadas")

## Question 2
¿Quién atiende primero en WhatsApp y Messenger?

A) **El mismo bot** que en el widget (menú, temas, artículos y correcciones). Escala a un humano con las mismas reglas. **(Recomendada)**
B) Directo a un agente humano (sin bot) en canales externos.
C) Configurable por canal (bot o humano).
D) Other (please describe after [Answer]: tag below)

[Answer]: A ("todas las recomendadas")

## Question 3
¿Cómo se muestran las opciones del bot (el menú) en cada canal?

A) Según los límites de cada canal:
   - **WhatsApp**: hasta 3 opciones como botones; de 4 a 10, como lista; más de 10, como texto numerado.
   - **Messenger**: hasta 13 opciones como respuestas rápidas; más, como texto numerado.

   El cliente siempre puede responder con el número (el bot ya lo entiende). **(Recomendada)**

B) Siempre texto numerado (más simple, menos visual).
C) Other (please describe after [Answer]: tag below)

[Answer]: A ("todas las recomendadas")

## Question 4
El cliente manda algo que no es texto (foto, audio, ubicación, sticker o documento). ¿Qué pasa?

A) Se guarda un mensaje de texto descriptivo («📷 Imagen recibida», «🎤 Audio recibido»…) con el identificador del archivo en los datos internos. Además:
   - Si está con el bot, el bot responde que por ahora solo entiende texto y ofrece el menú.
   - Si está con un agente, el agente lo ve como un mensaje más.

   No se descargan archivos en U2. **(Recomendada)**

B) Se ignora en silencio.
C) Se descarga y guarda el archivo (requiere almacenamiento de archivos; fuera de U2 en la propuesta).
D) Other (please describe after [Answer]: tag below)

[Answer]: A ("todas las recomendadas")

## Question 5
WhatsApp solo permite responder libremente dentro de las **24 h** posteriores al último mensaje del cliente; después exige plantillas aprobadas por Meta. ¿Cómo se maneja?

A) Dentro de la ventana se envía normalmente. Fuera de ella:
   - el mensaje del agente no se envía;
   - queda una nota interna «Ventana de 24 h cerrada: el cliente debe escribir primero»;
   - el panel lo muestra como no entregado.

   Las plantillas quedan fuera de U2. **(Recomendada)**

B) Configurar una plantilla genérica de reapertura («Tenemos una respuesta a tu caso, escríbenos») que se envía fuera de la ventana. Necesita una plantilla aprobada en Meta y su nombre.
C) Other (please describe after [Answer]: tag below)

[Answer]: A ("todas las recomendadas")

## Question 6
¿Qué pasa si falla el envío de un mensaje a WhatsApp o Messenger (Meta caído, token vencido, número inválido)?

A) Los errores transitorios (5xx, 429, red) se reintentan con full jitter, hasta 5 veces. Al agotarse:
   - el mensaje queda como **no entregado**;
   - se crea una nota interna para el agente;
   - se dispara la alerta `channel.delivery_failed` (warning).

   Los errores permanentes (4xx de Meta, como un token inválido) fallan sin reintento y generan la alerta `channel.misconfigured` (critical). El circuit breaker de U1 protege a Meta. **(Recomendada)**

B) Solo registrar en el log, sin avisar al agente.
C) Other (please describe after [Answer]: tag below)

[Answer]: A ("todas las recomendadas")

## Question 7
¿Registramos los acuses de entrega y lectura de Meta (enviado → entregado → leído)?

A) Sí, solo el estado del último envío por mensaje (`sent`, `delivered`, `read`, `failed`), actualizado por los webhooks de estado de Meta. El panel muestra los ✓✓ en U3. **(Recomendada)**
B) Solo «enviado o fallido» (sin procesar los webhooks de estado).
C) Other (please describe after [Answer]: tag below)

[Answer]: A ("todas las recomendadas")

## Question 8
¿Cómo se guardan las credenciales de Meta (token de acceso, secreto de la app, token de verificación)?

A) Como se aprobó en FR-07: el `Channel` guarda solo **referencias a variables de entorno** (p. ej. `WHATSAPP_TOKEN`), nunca el secreto. Cambiar una credencial requiere reiniciar con la variable nueva. **(Recomendada)**
B) Cifradas en la base de datos (Fernet, como el secreto de firma de U1). Así la consola (U3) puede editarlas sin reiniciar. Es un cambio respecto a lo aprobado en FR-07.
C) Other (please describe after [Answer]: tag below)

[Answer]: A ("todas las recomendadas")

## Question 9
¿Puede haber varios canales del mismo tipo (p. ej. dos números de WhatsApp o dos páginas de Facebook)?

A) Sí. Cada `Channel` se identifica por su id en Meta (`phone_number_id` o `page_id`) y el webhook enruta por ese id. Cada canal tiene nombre propio y sus conversaciones quedan etiquetadas. **(Recomendada)**
B) Uno por tipo.
C) Other (please describe after [Answer]: tag below)

[Answer]: A ("todas las recomendadas")

## Question 10
¿Qué se puede personalizar del widget desde la consola?

A) Una lista cerrada, validada al guardar:
   - colores (primario, fondo, texto), con contraste AA verificado;
   - radio de bordes;
   - fuente de una lista;
   - posición (abajo a la derecha o a la izquierda);
   - icono del lanzador (de un set);
   - título, saludo y texto del lanzador;
   - avatar (URL `https`);
   - idioma de los textos fijos (es).

   **Sin CSS ni HTML libre**, por seguridad. **(Recomendada)**

B) Lo de A, más un campo de CSS personalizado (riesgo de inyección y de romper el diseño).
C) Other (please describe after [Answer]: tag below)

[Answer]: A ("todas las recomendadas")

## Question 11
¿Desde qué páginas se puede instalar un widget (`allowed_origins`)?

A) Lista explícita de orígenes exactos (`https://www.wuala.com`). También se admite el comodín de subdominio (`https://*.wuala.com`), pero nunca `*` solo. Para publicar hace falta al menos un origen. Fuera de `DJANGO_ENV=local` se exige `https`. Un origen no permitido no puede cargar el iframe (bloqueado por `frame-ancestors`) ni abrir sesión (403). **(Recomendada)**
B) Permitir cualquier origen (más fácil de instalar, pero cualquiera podría incrustar el chat).
C) Other (please describe after [Answer]: tag below)

[Answer]: A ("todas las recomendadas")

## Question 12
¿Cómo se versiona la configuración del widget?

A) Se edita un **borrador**; la vista previa de la consola lo muestra en vivo. «Publicar» copia el borrador a la versión publicada y aumenta `version`. Las páginas instaladas reciben la publicada (caché + `ETag`), y el cambio llega en minutos sin tocar el snippet. Se guarda el historial de las versiones publicadas para volver a una anterior. **(Recomendada)**
B) Sin borrador: cada guardado se publica al instante.
C) Other (please describe after [Answer]: tag below)

[Answer]: A ("todas las recomendadas")

## Question 13
¿Puede la página que instala el widget pasar datos del visitante (p. ej. Wuala ya sabe su nombre, email o pedido)?

A) Sí, con `WualaSupport.identify({name, email, external_id})`, para no volver a preguntarlos. Esos datos se marcan como **«no verificados»** en el panel, porque cualquiera puede escribirlos en la página. **(Recomendada)**
B) Sí, y además con identidad **firmada**: el backend de la página firma los datos con un secreto del widget y entonces se marcan como verificados. Es más seguro pero requiere trabajo del lado de Wuala. Se puede dejar para después de U2.
C) No: el visitante siempre escribe sus datos.
D) Other (please describe after [Answer]: tag below)

[Answer]: A ("todas las recomendadas")

## Question 14
¿Con qué arranca una conversación abierta desde un widget?

A) Igual que hoy: el bot (menú). Cada widget solo cambia la apariencia y los textos. **(Recomendada)**
B) Configurable por widget: «bot» o «directo a humano», con una categoría inicial opcional (p. ej. un widget de «Soporte a wualers» que salta el menú principal).
C) Other (please describe after [Answer]: tag below)

[Answer]: A ("todas las recomendadas")

## Question 15
¿Qué pasa con el widget actual (sin clave, `?mode=full` y el iframe que ya usen) cuando exista el nuevo?

A) Sigue funcionando igual (P10): sin clave usa el tema y los textos por defecto y los orígenes de `CORS_ALLOWED_ORIGINS`. El nuevo modo se activa solo con `data-widget="KEY"`. **(Recomendada)**
B) Se migra todo al modo con clave y el modo sin clave queda obsoleto.
C) Other (please describe after [Answer]: tag below)

[Answer]: A ("todas las recomendadas")
