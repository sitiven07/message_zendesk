# Preguntas de seguimiento — wuala-support

Harold: en el chat escribiste "todas las recomendadas", pero en el archivo marcaste algunas respuestas distintas de la ⭐. Las que marcaste a mano tienen prioridad. Solo necesito aclarar estas dos:

## Question 1 (sobre la Pregunta 3 — nivel de validación)
Marcaste **A** (tests del backend + typecheck/build del frontend, **sin** prueba de punta a punta). En tu petición original pediste "realizar todo el proceso de validación de forma local y de funcionalidad". Con A, nadie levanta la aplicación real ni recorre los flujos como lo haría un usuario.

A) ⭐ Cambiar a **B**: incluir la prueba de humo de punta a punta automatizada (levanto el backend real y un script actúa como cliente y como agente por WebSocket)
B) Mantener **A**: solo tests automáticos + typecheck/build
X) Other (please describe after [Answer]: tag below)

[Answer]: a

## Question 2 (sobre la Pregunta 4 — casos atascados)
Marcaste **B** (umbral distinto para el barrido), pero no indicaste los minutos. ¿Cuántos minutos debe llevar un caso esperando una respuesta de IA o de integración antes de escalarlo a un humano?

A) 1 minuto
B) 5 minutos
C) 10 minutos
X) Other (please describe after [Answer]: tag below)

[Answer]: a

---

**Ya quedó registrado (no hace falta responder):**
- Pregunta 9 = **B**: no inicializo git y trabajo directamente sobre los archivos. Antes de modificar, guardo una copia de respaldo del código original fuera del proyecto, para poder revertir.
- Todo lo demás toma la recomendación ⭐ (Pregunta 0 = A).
