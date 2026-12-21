"""
Gate de cobertura por archivo (NFR-M5). Lee `.coverage` (coverage run con branch=true)
y falla si algún archivo crítico queda bajo su umbral (líneas + ramas combinadas).

Uso (desde infra/backend/):  python -m coverage run -m pytest -q && python ../../scripts/coverage_gate.py
"""

from __future__ import annotations

import fnmatch
import sys

import coverage

# patrón (relativo a backend/, con "/") → umbral %. Gana el umbral más alto que aplique.
THRESHOLDS: dict[str, float] = {
    "apps/integrations/tokens.py": 95,
    "apps/integrations/signing.py": 95,
    "apps/integrations/auth.py": 95,
    "apps/integrations/callbacks.py": 95,
    "apps/integrations/ingest.py": 90,
    "apps/integrations/handlers.py": 90,
    "apps/integrations/inbox.py": 90,
    "apps/contracts/*.py": 90,
    "apps/alerts/*.py": 90,
    # U2: omnicanal y widgets
    "apps/omnichannel/adapters/*.py": 95,
    "apps/omnichannel/ingest.py": 95,
    "apps/omnichannel/inbound.py": 90,
    "apps/omnichannel/outbound.py": 90,
    "apps/omnichannel/services.py": 90,
    "apps/omnichannel/api_v1.py": 90,
    "apps/widgets/schema.py": 95,
    "apps/widgets/services.py": 90,
    "apps/widgets/api_v1.py": 90,
    "apps/widgets/views.py": 90,
}


def threshold_for(path: str) -> float | None:
    matches = [t for pattern, t in THRESHOLDS.items() if fnmatch.fnmatch(path, pattern)]
    return max(matches) if matches else None


def main() -> int:
    cov = coverage.Coverage()
    cov.load()
    data = cov.get_data()
    failures, checked = [], 0
    for filename in sorted(data.measured_files()):
        rel = filename.replace("\\", "/").split("/backend/", 1)[-1]
        limit = threshold_for(rel)
        if limit is None or "/migrations/" in rel:
            continue
        analysis = cov._analyze(filename)  # noqa: SLF001 - API estable desde coverage 5
        nums = analysis.numbers
        percent = nums.pc_covered
        checked += 1
        status = "OK " if percent >= limit else "BAJO"
        print(f"{status} {percent:6.2f} % (min {limit:.0f} %)  {rel}")
        if percent < limit:
            failures.append(rel)
    if checked == 0:
        print("coverage_gate: no hay datos de cobertura de los archivos críticos", file=sys.stderr)
        return 2
    if failures:
        print(f"\ncoverage_gate: {len(failures)} archivo(s) bajo el umbral", file=sys.stderr)
        return 1
    print(f"\ncoverage_gate: {checked} archivos críticos en verde")
    return 0


if __name__ == "__main__":
    sys.exit(main())
