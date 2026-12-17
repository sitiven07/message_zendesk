# Pruebas unitarias: U1

```sh
cd backend
python -m pytest --collect-only -q             # 336 colectados, 0 errores de colección
python -m coverage run -m pytest -q            # 336 passed
python ../scripts/coverage_gate.py             # NFR-M5: 26 archivos críticos (make cov-gate)
npm test                                       # (raíz) Vitest 57 passed
```
- **Cobertura**: 91 % global (líneas y ramas).
  - Archivos críticos de U1: 98 %.
  - `tokens`, `signing`, `auth` y `callbacks`: entre 96 y 100 % (mínimo 95 %).
- **PBT (Hypothesis)**:
  - firma de ida y vuelta y mutación de un byte;
  - `parse` del token;
  - full jitter;
  - deduplicación de alertas;
  - `redact`/`mask`.
- **Suites nuevas**: `test_tokens`, `test_signing`, `test_ingest`, `test_callbacks`, `test_contracts`, `test_api_v1`, `test_alerts`, `test_resilience_u1` y `test_config_utils`.
