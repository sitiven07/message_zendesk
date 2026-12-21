#!/usr/bin/env sh
# Architecture Gate (AGATE) — wuala-support.
# Reglas bloqueantes compiladas de las extensiones activas (ver bfi-docs/.../code-generation-plan.md):
#   DJ-SEC-01/02/03/04/07 · DJ-ASYNC-02/04/05 · DJ-MODEL-02 · AIN-RES-02 · INT-OUT-01/02/03 · FE-QA-06 (adaptado)
#   amendment-1 (U1): AGATE-15 (imports entre apps por fachada) · AGATE-16 (ingesta sin I/O externo)
#                     AGATE-17 (toda tarea enrutada a una cola)
# Revisión humana (no bloquean): AIN-RES-01, AIN-RES-03.
# Contrato: POSIX + python3 sin dependencias; una línea ✅/❌ por regla; exit 0/1; < 10 s.
# Uso: sh infra/ci/architecture-gate.sh [raíz-del-proyecto]
set -eu
ROOT="${1:-$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)}"
PYTHON="${PYTHON:-python3}"
# Comprueba que el intérprete ejecuta (en Windows, python3 puede ser el atajo de Microsoft Store).
"$PYTHON" -c "" >/dev/null 2>&1 || PYTHON=python
exec "$PYTHON" - "$ROOT" <<'PY'
import ast
import re
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(sys.argv[1]).resolve()
BACKEND = ROOT / "infra" / "backend"
APPS = BACKEND / "apps"
SETTINGS = BACKEND / "config"
failures = 0


def files(*patterns: str, base: Path = APPS) -> list[Path]:
    """Alcance plano + subpaquete (AGATE-03): foo.py y foo/*.py."""
    out: set[Path] = set()
    for pat in patterns:
        out.update(p for p in base.glob(pat) if p.is_file() and "migrations" not in p.parts)
    return sorted(out)


def grep(paths, regex: str):
    rx = re.compile(regex)
    hits = []
    for p in paths:
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            if rx.search(line):
                hits.append(f"{p.relative_to(ROOT)}:{n}: {line.strip()}")
    return hits


def report(rule: str, desc: str, targets, violations, *, review: bool = False) -> None:
    global failures
    if not targets:  # AGATE-03: un objetivo inexistente nunca es un ✅
        failures += 0 if review else 1
        print(f"{'⚠️ ' if review else '❌'} {rule} {desc}: sin objetivo que revisar (AGATE-03)")
        return
    if violations:
        mark = "⚠️ " if review else "❌"
        failures += 0 if review else 1
        print(f"{mark} {rule} {desc}: {len(violations)} hallazgo(s)")
        for v in violations[:20]:
            print(f"      {v}")
    else:
        print(f"✅ {rule} {desc} ({len(targets)} objetivo(s))")


settings_files = files("settings*.py", base=SETTINGS)
tasks = files("*/tasks.py", "*/tasks/*.py")
models = files("*/models.py", "*/models/*.py")
api_layer = files("*/views.py", "*/views/*.py", "*/api/*.py", "*/consumers.py", "*/serializers.py", "*/serializers/*.py")
serializers = files("*/serializers.py", "*/serializers/*.py", "*/api/serializers*.py")
# Adaptadores salientes de este stack: cliente OpenAPI de Wuala y cliente del LLM.
# amendment-1: callbacks salientes y notificación a Slack. U2: Graph API de Meta (WhatsApp/Messenger).
adapters = [
    p
    for p in (
        APPS / "integrations" / "openapi.py",
        APPS / "knowledge" / "ai.py",
        APPS / "integrations" / "callbacks.py",
        APPS / "alerts" / "notify.py",
        APPS / "omnichannel" / "adapters" / "graph.py",
    )
    if p.exists()
]


def adapter_text(path: Path) -> str:
    """El adaptador más la tarea de su app: el reintento puede vivir en la tarea (run_resilient)."""
    tasks_py = path.parent / "tasks.py"
    return path.read_text("utf-8") + (tasks_py.read_text("utf-8") if tasks_py.exists() else "")

# ------------------------------------------------------------------ Django · seguridad
report("DJ-SEC-01", "sin exec/eval en settings", settings_files, grep(settings_files, r"exec\(open\(|\beval\("))
report(
    "DJ-SEC-02",
    "SECRET_KEY no literal",
    settings_files,
    [h for h in grep(settings_files, r"^\s*SECRET_KEY\s*=\s*['\"]") if "settings_test.py" not in h],
)
report(
    "DJ-SEC-03",
    "DEBUG no forzado a True / hosts sin comodín",
    settings_files,
    grep([s for s in settings_files if s.name != "settings_test.py"], r"^\s*DEBUG\s*=\s*True|ALLOWED_HOSTS\s*=\s*\[\s*['\"]\*"),
)
main_settings = SETTINGS / "settings.py"
report(
    "DJ-SEC-04",
    "REST_FRAMEWORK definido en settings efectivos",
    [main_settings] if main_settings.exists() else [],
    [] if main_settings.exists() and re.search(r"^REST_FRAMEWORK\s*=", main_settings.read_text("utf-8"), re.M)
    else ["config/settings.py: falta REST_FRAMEWORK"],
)
report("DJ-SEC-07", "sin os.system/subprocess en la capa API", api_layer, grep(api_layer, r"os\.system\(|subprocess\.(call|run|Popen)\("))

# ------------------------------------------------------------------ Django · asíncrono y modelo
report("DJ-ASYNC-02", "sin encolar desde serializers", serializers, grep(serializers, r"\.delay\(|apply_async"))
report("DJ-ASYNC-04", "tareas sin except vacío ni gc.collect", tasks, grep(tasks, r"except\s*:\s*(pass)?\s*$|gc\.collect\(\)"))

reqs = files("requirements*.txt", base=BACKEND)
dupes = []
for req in reqs:
    seen: dict[str, str] = {}
    for line in req.read_text("utf-8").splitlines():
        m = re.match(r"^([A-Za-z0-9_.\-]+)==([^\s;\\]+)", line)
        if m:
            name = m[1].lower().replace("_", "-")
            if name in seen and seen[name] != m[2]:
                dupes.append(f"{req.name}: {name} {seen[name]} vs {m[2]}")
            seen[name] = m[2]
report("DJ-ASYNC-05", "sin dependencias duplicadas con versiones distintas", reqs, dupes)
report("DJ-MODEL-02", "sin default mutable en modelos", models, grep(models, r"default=\[\]|default=\{\}"))

# ------------------------------------------------------------------ async-integration
retry_tasks = [t for t in tasks if re.search(r"retr(y|ies)|run_resilient", t.read_text("utf-8"))]
report(
    "AIN-RES-02",
    "tareas con reintento declaran límite acotado",
    retry_tasks,
    [f"{t.relative_to(ROOT)}: reintenta sin max_retries" for t in retry_tasks if "max_retries" not in t.read_text("utf-8")],
)
report(
    "AIN-RES-01",
    "guarda de idempotencia en módulos de tarea [revisión]",
    tasks,
    [
        f"{t.relative_to(ROOT)}: sin guarda visible (validar a mano)"
        for t in tasks
        if not re.search(r"idempot|is_current|status !=|cache\.add|already|\.exists\(|get_or_create", t.read_text("utf-8"))
    ],
    review=True,
)
terminal = grep(
    files("*.py", base=SETTINGS) + files("*/tasks.py", "*/dispatch.py"),
    r"dead[_-]?letter|task_reject_on_worker_lost|escalate_stuck|on_exhausted",
)
report("AIN-RES-03", "estado terminal tras agotar reintentos [revisión]", terminal, [], review=True)

# ------------------------------------------------------------------ integraciones salientes
report(
    "INT-OUT-01",
    "control de tasa por proveedor",
    adapters,
    [f"{a.relative_to(ROOT)}: sin rate limit" for a in adapters if not re.search(r"RateLimit|Limiter|for_provider\(|Bulkhead|bulkhead_for\(", a.read_text("utf-8"))],
)
report(
    "INT-OUT-02",
    "reintento con backoff acotado",
    adapters,
    [f"{a.relative_to(ROOT)}: sin política de reintento" for a in adapters if not re.search(r"retry_reads|backoff|jitter|run_resilient", adapter_text(a))],
)

HTTP_FUNCS = {"get", "post", "put", "patch", "delete", "request", "stream"}
CLIENTS = {"Client", "AsyncClient", "ClientSession"}


def missing_timeouts(path: Path):
    tree = ast.parse(path.read_text("utf-8"))
    out = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        owner = node.func.value
        owner_name = owner.id if isinstance(owner, ast.Name) else None
        kw = {k.arg for k in node.keywords}
        # httpx.get(...) / requests.post(...) a nivel de módulo: timeout explícito.
        if owner_name in {"httpx", "requests"} and node.func.attr in HTTP_FUNCS and "timeout" not in kw:
            out.append(f"{path.relative_to(ROOT)}:{node.lineno}: {owner_name}.{node.func.attr} sin timeout=")
        # Construcción de cliente sin timeout.
        if node.func.attr in CLIENTS and "timeout" not in kw:
            out.append(f"{path.relative_to(ROOT)}:{node.lineno}: {node.func.attr}(...) sin timeout=")
    return out


report("INT-OUT-03", "timeout explícito en llamadas y clientes", adapters, [v for a in adapters for v in missing_timeouts(a)])

# ------------------------------------------------------------------ amendment-1 (U1)
# Fachadas públicas de cada app. `tasks` se admite solo para obtener el objeto tarea que se
# encola con dispatch.safe_delay; `ws_auth` es la fachada de autenticación WS de accounts.
FACADES = {
    "services", "models", "realtime", "dispatch", "resilience", "openapi", "rules", "handlers",
    "permissions", "schemas", "auth", "engine", "tasks", "ws_auth",
}


def cross_app_imports(path: Path):
    """AGATE-15: `apps.<otra>.<módulo>` solo si el módulo es una fachada pública."""
    own = path.relative_to(APPS).parts[0]
    out = []
    for node in ast.walk(ast.parse(path.read_text("utf-8"))):
        names = []
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("apps."):
            parts = node.module.split(".")
            names = [(parts, alias.name) for alias in node.names]
        elif isinstance(node, ast.Import):
            names = [(a.name.split("."), None) for a in node.names if a.name.startswith("apps.")]
        for parts, alias in names:
            if len(parts) < 2 or parts[1] == own:
                continue
            module = parts[2] if len(parts) > 2 else alias
            if module not in FACADES:
                out.append(f"{path.relative_to(ROOT)}:{node.lineno}: apps.{parts[1]}.{module}")
    return out


app_modules = [p for p in files("*/*.py", "*/*/*.py") if "tests" not in p.parts and "management" not in p.parts]
report("AGATE-15", "imports entre apps solo por fachada", app_modules, [v for p in app_modules for v in cross_app_imports(p)])

ingest_files = [
    p
    for p in (
        APPS / "integrations" / "ingest.py",
        APPS / "integrations" / "api_v1.py",
        APPS / "omnichannel" / "ingest.py",  # U2: webhook de Meta
        APPS / "omnichannel" / "api_v1.py",
    )
    if p.exists()
]
report(
    "AGATE-16",
    "ingesta sin httpx ni cliente OpenAPI (sin I/O externo en la petición)",
    ingest_files,
    grep(ingest_files, r"^\s*(import httpx|from httpx)|OpenAPIClient|get_wuala_client|\.send\(|graph\.post"),
)

routes_src = (SETTINGS / "settings.py").read_text("utf-8")
routes_block = re.search(r"CELERY_TASK_ROUTES\s*=\s*\{(.*?)\n\}", routes_src, re.S)
route_keys = re.findall(r"[\"']([\w.*]+)[\"']\s*:", routes_block[1]) if routes_block else []
unrouted = []
for t in tasks:
    module = ".".join(t.relative_to(BACKEND).with_suffix("").parts)
    for node in ast.walk(ast.parse(t.read_text("utf-8"))):
        if isinstance(node, ast.FunctionDef) and any(
            "shared_task" in ast.unparse(d) for d in node.decorator_list
        ):
            name = f"{module}.{node.name}"
            if not any(re.fullmatch(k.replace(".", r"\.").replace("*", ".*"), name) for k in route_keys):
                unrouted.append(f"{t.relative_to(ROOT)}: {name} sin ruta en CELERY_TASK_ROUTES")
report("AGATE-17", "toda tarea enrutada a una cola", tasks, unrouted)

# ------------------------------------------------------------------ frontend (FE-QA-06 adaptado)
vitest = ROOT / "vitest.config.ts"
FE_PURE = (
    "infra/packages/support-sdk/src/messages.ts",
    "infra/apps/agent-desk/src/store.ts",
    "infra/apps/widget/src/theme.ts",  # U2
    "infra/apps/widget/src/embedBridge.ts",  # U2: seguridad del postMessage
)
fe_targets = [p for p in (vitest, *(ROOT / m for m in FE_PURE)) if p.exists()]
fe_problems = []
if vitest.exists():
    cfg = vitest.read_text("utf-8")
    for mod in FE_PURE:
        if not re.search(re.escape(mod) + r'"\s*:\s*\{[^}]*branches:\s*100', cfg):
            fe_problems.append(f"vitest.config.ts: falta umbral branches:100 para {mod}")
for test in (
    "infra/packages/support-sdk/src/messages.test.ts",
    "infra/apps/agent-desk/src/store.test.ts",
    "infra/apps/agent-desk/src/api.test.ts",
    "infra/apps/widget/src/embedBridge.test.ts",
    "infra/apps/widget/src/embed.test.ts",
):
    if not (ROOT / test).exists():
        fe_problems.append(f"falta {test}")
api_test = ROOT / "infra/apps/agent-desk/src/api.test.ts"
if api_test.exists() and "msw" not in api_test.read_text("utf-8"):
    fe_problems.append("api.test.ts no usa MSW (HTTP real prohibido)")
report(
    "FE-QA-06",
    "100 % ramas en lógica pura crítica (messages/store/theme/embedBridge) exigido por Vitest + MSW en api",
    fe_targets if len(fe_targets) == 1 + len(FE_PURE) else [],
    fe_problems,
)

print()
print("AGATE:", "❌ FALLA" if failures else "✅ VERDE", f"({failures} regla(s) bloqueante(s) con fallas)")
sys.exit(1 if failures else 0)
PY
