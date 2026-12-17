# Plan de Diseño Funcional — wuala-support-hardening

- [x] Analizar el contexto de la unidad (unidad única; requisitos RF-01..08 y RNF-01..06)
- [x] Modelar el ciclo de vida idempotente de `Correction` (RF-03)
- [x] Modelar la política de reintento y escalamiento de las tareas + barrido de casos atascados (RF-02)
- [x] Modelar el rate limiter y el circuit breaker salientes (RF-06)
- [x] Definir el esquema de validación de reglas y facts (RF-05)
- [x] Definir las reglas de validación de entradas REST/WS/CSAT (RF-04)
- [x] Definir la lógica de readiness (RF-08)
- [x] Identificar las propiedades PBT (PBT-01, consultiva en modo parcial)
- [x] Escenarios de abuso (SECURITY-11)

## Preguntas
No hay preguntas abiertas: las decisiones que afectan al diseño (umbral de 60 s, 2 reintentos, sin reintentar escrituras, `Idempotency-Key`, rate limit de 10/s, compatibilidad WS/REST, migraciones aditivas) quedaron fijadas en Requirements Analysis (P2-P10 y seguimiento). El usuario pidió "en el menor tiempo posible".
