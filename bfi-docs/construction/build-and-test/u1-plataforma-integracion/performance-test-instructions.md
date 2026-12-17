# Rendimiento: U1 (NFR-R1)

- **Medición**: escenario 13 de `scripts/smoke_e2e.py`. Envía 200 webhooks secuenciales contra uvicorn real con SQLite.
  - Aceptación en el servidor (métrica `ingest` de `/api/v1/ops/metrics`): **p95 ≤ 20 ms**, meta < 50 ms ✅.
  - Cliente con el procesamiento en línea (Celery eager): p50 ≈ 48 ms, p95 ≈ 67 ms. Es informativo: en producción el procesamiento lo hace el worker.
- **Por construcción**: la ingesta no hace I/O externo (AGATE-16) y hace ≤ 6 consultas por pedido (`test_accept_does_no_external_io_and_few_queries`). El conteo de saturación se cachea 2 s.
- **CONSEQ (A1-D11)**: no hay prueba de carga concurrente. El p95 bajo concurrencia real, con Postgres y varios workers, no está medido.
