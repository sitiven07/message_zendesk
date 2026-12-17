"""
Cliente OpenAPI genérico para la API de Wuala.

Carga el spec (YAML/JSON, ruta local o URL), indexa las operaciones por
`operationId` y permite llamarlas con `call("cancelOrder", params, body)`.
Agregar un endpoint nuevo a Wuala = actualizar el spec y crear una regla en el
admin; no hace falta escribir código.

En INTEGRATIONS_MODE=mock se usa el MISMO cliente con un transporte HTTP en
memoria (mock_transport.py): así el camino de código es idéntico al real.
"""

from __future__ import annotations

import functools
import logging
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

import httpx
import yaml
from django.conf import settings

from .resilience import (
    Bulkhead,
    CircuitBreaker,
    CircuitOpen,
    IntegrationError,
    NotFound,
    RateLimited,
    RateLimiter,
    TransientError,
    for_provider,
    guarded_call,
    parse_retry_after,
    retry_reads,
)

log = logging.getLogger(__name__)
DEFAULT_SPEC = Path(__file__).parent / "specs" / "wuala-openapi.yaml"
HTTP_METHODS = {"get", "post", "put", "patch", "delete"}


__all__ = [
    "CircuitOpen",
    "IntegrationError",
    "NotFound",
    "OpenAPIClient",
    "RateLimited",
    "TransientError",
    "get_wuala_client",
    "load_spec",
]


@dataclass(frozen=True)
class Operation:
    operation_id: str
    method: str
    path: str
    path_params: tuple[str, ...]
    query_params: tuple[str, ...]
    required: tuple[str, ...]
    summary: str = ""


def parse_spec(spec: dict) -> dict[str, Operation]:
    ops: dict[str, Operation] = {}
    for path, item in (spec.get("paths") or {}).items():
        shared = item.get("parameters", [])
        for method, op in item.items():
            if method not in HTTP_METHODS or "operationId" not in op:
                continue
            params = shared + op.get("parameters", [])
            ops[op["operationId"]] = Operation(
                operation_id=op["operationId"],
                method=method.upper(),
                path=path,
                path_params=tuple(p["name"] for p in params if p.get("in") == "path"),
                query_params=tuple(p["name"] for p in params if p.get("in") == "query"),
                required=tuple(p["name"] for p in params if p.get("required")),
                summary=op.get("summary", ""),
            )
    return ops


def load_spec(source: str | None = None) -> dict:
    source = source or settings.INTEGRATIONS["WUALA_OPENAPI_SPEC"] or str(DEFAULT_SPEC)
    if source.startswith(("http://", "https://")):
        resp = httpx.get(source, timeout=settings.INTEGRATIONS["HTTP_TIMEOUT"])
        resp.raise_for_status()
        text = resp.text
    else:
        text = Path(source).read_text(encoding="utf-8")
    return yaml.safe_load(text)


class OpenAPIClient:
    """
    Cliente por operationId con timeouts, rate limit saliente, circuit breaker
    y reintentos SOLO en lecturas (GET). Las escrituras viajan con
    `Idempotency-Key` y nunca se reintentan aquí. Úsese como context manager.
    """

    def __init__(
        self,
        spec: dict,
        *,
        base_url: str,
        token: str = "",
        transport: httpx.BaseTransport | None = None,
        provider: str = "wuala",
        limiter: RateLimiter | None = None,
        breaker: CircuitBreaker | None = None,
        bulkhead: Bulkhead | None = None,
    ):
        cfg = settings.INTEGRATIONS
        self.operations = parse_spec(spec)
        headers = {"Accept": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        default_limiter, default_breaker, default_bulkhead = for_provider(provider)
        self.limiter = limiter or default_limiter
        self.breaker = breaker or default_breaker
        self.bulkhead = bulkhead or default_bulkhead
        self.retries = int(cfg.get("READ_RETRIES", 2))
        self.retry_base = float(cfg.get("RETRY_BASE_SECONDS", 0.5))
        self.retry_cap = float(cfg.get("RETRY_MAX_SECONDS", 5))
        self.http = httpx.Client(
            base_url=base_url.rstrip("/"),
            headers=headers,
            transport=transport,
            timeout=httpx.Timeout(cfg["HTTP_TIMEOUT"]),
        )

    # -- ciclo de vida
    def close(self) -> None:
        self.http.close()

    def __enter__(self) -> OpenAPIClient:
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def has(self, operation_id: str) -> bool:
        return operation_id in self.operations

    def call(
        self,
        operation_id: str,
        params: dict | None = None,
        body: dict | None = None,
        *,
        idempotency_key: str | None = None,
        timeout: float | None = None,
    ) -> dict:
        """`timeout` (aditivo, U1) acota esta llamada; el presupuesto de los contratos lo usa."""
        op = self.operations.get(operation_id)
        if op is None:
            raise IntegrationError(f"operationId desconocido: {operation_id}")
        params = {k: v for k, v in (params or {}).items() if v not in (None, "")}
        missing = [p for p in op.required if p not in params]
        if missing:
            raise IntegrationError(f"{operation_id}: faltan parámetros {missing}")
        path = op.path
        for name in op.path_params:
            path = path.replace("{" + name + "}", quote(str(params[name]), safe=""))
        query = {k: params[k] for k in op.query_params if k in params}
        headers = {"Idempotency-Key": idempotency_key} if idempotency_key and op.method != "GET" else None

        def attempt() -> dict:
            return self._send(operation_id, op.method, path, query, body, headers, timeout)

        if op.method == "GET":
            return retry_reads(attempt, retries=self.retries, base=self.retry_base, cap=self.retry_cap)
        return attempt()

    def _send(self, operation_id, method, path, query, body, headers, timeout=None) -> dict:
        extra = {"timeout": timeout} if timeout is not None else {}

        def request() -> httpx.Response:
            try:
                return self.http.request(
                    method, path, params=query, json=body if body else None, headers=headers, **extra
                )
            except httpx.HTTPError as exc:
                self.breaker.on_failure()
                raise TransientError(f"{operation_id}: {type(exc).__name__}: {exc}") from exc

        resp = guarded_call(self.breaker, self.limiter, self.bulkhead, request)
        status = resp.status_code
        if status == 429 or status >= 500:
            self.breaker.on_failure()
            raise TransientError(
                f"{operation_id}: HTTP {status}", retry_after=parse_retry_after(resp.headers.get("Retry-After"))
            )
        # Un 4xx es respuesta válida del proveedor: no cuenta como caída.
        self.breaker.on_success()
        if status == 404:
            raise NotFound(f"{operation_id}: no encontrado")
        if status >= 400:
            raise IntegrationError(f"{operation_id}: HTTP {status} {resp.text[:200]}")
        try:
            return resp.json() if resp.content else {}
        except ValueError as exc:
            raise IntegrationError(f"{operation_id}: respuesta no es JSON") from exc


@functools.lru_cache(maxsize=1)
def _cached_spec() -> dict:
    return load_spec()


def get_wuala_client() -> OpenAPIClient:
    cfg = settings.INTEGRATIONS
    if cfg["MODE"] == "live":
        return OpenAPIClient(_cached_spec(), base_url=cfg["WUALA_API_URL"], token=cfg["WUALA_API_TOKEN"])
    from .mock_transport import mock_transport

    return OpenAPIClient(_cached_spec(), base_url="http://wuala.mock/v1", transport=mock_transport())
