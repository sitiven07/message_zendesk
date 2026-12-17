# Componentes de frontend: U2 Omnicanal e iframe instalable

**Decisiones**: FD-U2 Q10..Q15 = A.

Alcance:
- `embed.js`, el cargador de la página anfitriona;
- el modo con clave del widget (`apps/widget`).

La pantalla de edición de widgets y canales es de U3 (consola). En U2 se administra por API y admin.

## 1. `embed.js` (`backend/apps/widgets/static/widgets/embed.js`)
Sin dependencias, < 5 KB minificado y sin módulos (un IIFE). Está pensado para `<script async>`.

**Instalación**:
```html
<script src="https://soporte.wuala.com/static/widgets/embed.js" data-widget="wk_…" async></script>
```

| Parte | Responsabilidad |
|---|---|
| `boot()` | Lee los datos del script actual:<ul><li>`data-widget` (obligatorio, `^wk_[a-z2-7]{16}$`); si falta o es inválido, un `console.warn` y nada más</li><li>la base del backend, tomada del `src` del script (o `WIDGET_ASSET_BASE`)</li></ul>Evita la doble carga con `window.WualaSupport?.loaded` |
| `loadConfig()` | `fetch` de la configuración pública, con `credentials: "omit"`. Un 404 o un error de red no deja rastro visible, solo el `console.warn` |
| `Launcher` | Botón accesible (`<button aria-label=launcher_label>`) en un **Shadow DOM** cerrado, para no heredar ni romper el CSS de la página.<ul><li>Lleva el color, el ícono SVG en línea (de un set de 4) y la posición.</li><li>Muestra una insignia de no leídos (`aria-live=polite`).</li><li>Usa `z-index: 2147483000`.</li></ul> |
| `Frame` | `<iframe>` creado **al primer clic** (carga diferida).<ul><li>`sandbox="allow-scripts allow-same-origin allow-forms allow-popups"`</li><li>`title` = título del widget</li><li>`allow="clipboard-write"`</li></ul>En escritorio mide 380×600 (`max-height: calc(100vh - 100px)`). Por debajo de 640 px ocupa toda la pantalla |
| `bridge` | `message` listener. Acepta solo si `event.origin === backendOrigin` **y** `event.source === frame.contentWindow` y además `source/v` son correctos (BR-EM-01/02). Maneja `ready`, `unread`, `close` y `resize` |
| API pública `window.WualaSupport` | <ul><li>`open()`</li><li>`close()`</li><li>`identify({name, email, external_id})` (se encola hasta `ready`)</li><li>`on(event, fn)`, con `open`, `close` y `unread`</li></ul>No hay métodos que expongan el token ni la conversación |
| Estado | Abierto o cerrado en `localStorage["ws:<key>:open"]`, con `try/catch` (Safari en modo privado) |

Rendimiento:
- Una sola petición antes de la interacción (la de configuración).
- El iframe y su bundle se cargan al hacer clic.
- Sin consultas al DOM tipo `polling`: solo listeners.

## 2. Página del iframe (`/embed/frame/<key>/`)
Es la plantilla del backend que monta el bundle del widget actual en **modo clave**. Inyecta un JSON en línea con `{key, apiBase, wsBase, config publicada, preview}`, escapado con `json_script`.

Cabeceras:
- `Content-Security-Policy: frame-ancestors …` (BR-WG-05);
- `default-src 'self'`;
- `connect-src` hacia la API y el WS;
- `img-src 'self' https:` (el avatar).

## 3. Widget (`apps/widget`): cambios aditivos
| Componente o módulo | Cambio |
|---|---|
| `theme.ts` (nuevo) | Convierte `theme` a variables CSS `--ws-primary`, `--ws-bg`, `--ws-text`, `--ws-on-primary`, `--ws-radius` y `--ws-font`. Por defecto, el tema actual. Es una función pura (Vitest) |
| `embedBridge.ts` (nuevo) | Del lado del iframe:<ul><li>emite `ready`, `unread`, `close` y `resize`</li><li>acepta `open` e `identify` solo de orígenes publicados</li><li>acepta `preview:config` solo con `preview` y el origen de la consola</li></ul>Sin `"*"` como destino de `postMessage`: usa el origen del padre, validado (`document.referrer`, que se contrasta con los publicados) |
| `App.tsx` | Si existe la configuración embebida, aplica el tema y los textos (título, saludo como encabezado) y muestra el botón de cerrar, que emite `close`. Sin la configuración embebida, el comportamiento es el actual (P10, `?mode=full` intacto) |
| `session` (SDK) | `createSession({widgetKey?})`. Agrega `widget_key` solo si viene. El `resume_token` va en `localStorage` del iframe, separado por clave (`ws:<key>:resume`) |
| `identify` | Al recibir `identify`, hace `PATCH /api/widget/customer/` con el token del widget (aditivo; BR-WG-07). Los datos se validan en el servidor |
| Estados de error | <ul><li>`origin_not_allowed`: «Este chat no está habilitado en este sitio».</li><li>`widget_not_found`: el lanzador no aparece.</li><li>Sin conexión: el reintento del SDK (que ya existe).</li></ul> |

## 4. Accesibilidad e iconografía (FE-B, FE-C)
- El contraste AA se garantiza en el servidor (BR-WG-01). Los botones tienen foco visible con `outline` de 2 px.
- `Esc` cierra el chat. El foco pasa al iframe al abrir y vuelve al lanzador al cerrar.
- Los íconos son SVG en línea de un set propio (chat, help, headset, sparkles), sin fuentes de íconos externas.
- Se respeta `prefers-reduced-motion`.
- Estilo futurista sobrio: superficie con desenfoque suave en el lanzador y transición de 150 ms.

## 5. Pruebas previstas
- **Vitest + jsdom para `embed.js`**:
  - clave inválida;
  - doble carga;
  - creación diferida del iframe;
  - rechazo de mensajes de otro origen o de otra fuente;
  - cola de `identify` hasta `ready`;
  - pantalla completa en móvil;
  - persistencia del estado abierto.
- **Vitest para `theme.ts` y `embedBridge.ts`**: umbral del 100 % de ramas (se mantiene FE-QA-06).
- **Tamaño**: test que falla si `embed.js` pesa más de 5 KB minificado.
