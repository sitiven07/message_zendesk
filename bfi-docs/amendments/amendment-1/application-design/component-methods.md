# Firmas de métodos: Amendment 1

> Las reglas de negocio detalladas (estados, validaciones y errores) se definen en el Functional Design de cada unidad. Aquí solo se fijan las firmas, los tipos y el propósito. Los parámetros `*, clock=None, cache=None, client=None` permiten inyectar dependencias en los tests.

## C-03 `integrations.resilience` (ampliado)
```python
def full_jitter(attempt: int, *, base: float = 0.5, cap: float = 30.0, rand=random.random) -> float
    """Retraso en [0, min(cap, base·2^attempt)]."""

class Bulkhead:
    def __init__(self, provider: str, limit: int, *, ttl: int = 60, cache=None): ...
    def __enter__(self) -> "Bulkhead"      # TransientError("bulkhead_full") si se alcanza el límite
    def __exit__(self, *exc) -> None        # libera el cupo siempre

def on_breaker_open(hook: Callable[[str], None]) -> None   # registro (lo usa alerts)
def for_provider(provider: str) -> tuple[RateLimiter, CircuitBreaker, Bulkhead]
```

## C-02 `conversations.dispatch` (ampliado)
```python
def on_broker_down(hook: Callable[[str, BaseException], None]) -> None
def safe_delay(task, *args, on_fail=None, queue: str | None = None, **kwargs) -> bool   # queue: aditivo
```

## C-01 `config.cache`
```python
def cached(key: str, ttl: int, compute: Callable[[], T], *, stale_ttl: int = 30, lock_ttl: int = 10, cache=None) -> T
    """Cache-aside: un solo proceso recalcula (lock) y los demás reciben el valor anterior."""
def invalidate(*keys: str) -> None
def etag_for(payload: bytes | str) -> str
```

## C-04 `integrations` (tokens, ingesta y callbacks)
```python
# tokens.py
@dataclass(frozen=True, slots=True)
class IssuedToken: token: str; record: IntegrationToken    # el texto plano solo vive aquí
def issue_token(integration: Integration, *, scopes: Iterable[str], expires_at: datetime | None, by: Agent) -> IssuedToken
def verify_token(raw: str, *, now: datetime | None = None) -> IntegrationToken     # AuthenticationFailed
def revoke_token(token_id: int, *, by: Agent) -> IntegrationToken
def rotate_token(token_id: int, *, by: Agent, grace: timedelta = timedelta(hours=24)) -> IssuedToken
def mask(raw: str) -> str                                                           # "wst_ab12cd34…"

# auth.py
class IntegrationTokenAuthentication(BaseAuthentication):
    def authenticate(self, request) -> tuple[IntegrationPrincipal, IntegrationToken] | None
class HasScope(BasePermission): required_scope: str     # vista.required_scope

# signing.py
def sign(secret: bytes, timestamp: int, body: bytes) -> str                         # "sha256=<hex>"
def verify(secret: bytes, timestamp: int, body: bytes, signature: str, *, now: int, window: int = 300) -> None   # SignatureError
def claim_nonce(integration_id: int, signature: str, *, ttl: int = 600) -> bool     # cache.add → O(1)

# ingest.py
@dataclass(frozen=True, slots=True)
class Envelope: type: str; data: dict; callback_url: str | None
def parse_envelope(body: bytes, *, max_bytes: int) -> Envelope                      # ValidationError, PayloadTooLarge
def accept(integration: Integration, key: str, env: Envelope) -> tuple[InboundRequest, bool]   # (req, created)
def check_capacity() -> None                                                        # Overloaded(retry_after)

# handlers.py
Handler = Callable[[InboundRequest], dict]
def register(type_: str, scope: str) -> Callable[[Handler], Handler]                 # decorador
def handle(req: InboundRequest) -> dict
# tasks.py
def process_inbound(request_id: int) -> None                                        # cola ingest
def deliver_callback(request_id: int) -> None                                       # cola callbacks

# callbacks.py
def assert_safe_url(url: str, *, resolver=socket.getaddrinfo, require_https: bool) -> None   # UnsafeURL
def post_signed(url: str, payload: dict, *, secret: bytes, client: httpx.Client) -> httpx.Response
```

## C-05 `contracts`
```python
@dataclass(frozen=True, slots=True)
class Violation: code: str; message: str; path: str = ""
@dataclass(frozen=True, slots=True)
class ValidationResult: status: Literal["valid","invalid","error"]; facts: dict; violations: tuple[Violation, ...]; duration_ms: int

class ContractEngine:
    def __init__(self, client: OpenAPIClient, *, clock=time.monotonic): ...
    def validate(self, contract: Contract, data: dict) -> ValidationResult
    def execute(self, contract: Contract, data: dict, *, idempotency_key: str) -> dict

# services.py (fachada)
def get_contract(key: str) -> Contract                                              # caché por clave y versión
def validate(key: str, data: dict, *, origin: Origin, budget_s: float = 5.0) -> ContractValidation
def execute(key: str, data: dict, *, origin: Origin, idempotency_key: str) -> ContractValidation | Correction
def validate_definition(contract: Contract) -> None                                 # clean()
```

## C-06 `alerts`
```python
def raise_alert(kind: str, *, severity: Severity, source: str, message: str, data: dict | None = None,
                fingerprint: str | None = None, silence_s: int | None = None) -> Alert
def ack(alert_id: int, *, by: Agent) -> Alert
def resolve(alert_id: int, *, by: Agent | None = None) -> Alert
# notify.py
def broadcast(alert: Alert) -> None                                                 # realtime.publish(AGENTS_GROUP, "alert", …)
def send_slack(alert_id: int) -> None                                               # tarea, cola callbacks
```

## C-07 `omnichannel`
```python
@dataclass(frozen=True, slots=True)
class InboundMessage: channel_kind: str; external_id: str; thread_id: str; sender_name: str; text: str; reply_value: str | None; ts: int
@dataclass(frozen=True, slots=True)
class OutboundMessage: thread_id: str; text: str; options: tuple[tuple[str, str], ...] = ()

class ChannelAdapter(Protocol):
    kind: ClassVar[str]
    def verify(self, request: HttpRequest, channel: Channel) -> None                # InvalidSignature
    def challenge(self, request: HttpRequest, channel: Channel) -> HttpResponse | None
    def parse(self, body: bytes) -> list[InboundMessage]
    def send(self, channel: Channel, msg: OutboundMessage, *, client: httpx.Client) -> str   # id externo

def register_adapter(cls: type[ChannelAdapter]) -> type[ChannelAdapter]
def get_adapter(kind: str) -> ChannelAdapter
# services.py
def ingest(channel: Channel, messages: list[InboundMessage]) -> int                 # → conversations.services
def deliver(message_id: int) -> None                                                # tarea, cola ingest
def to_outbound(message: Message) -> OutboundMessage                                # opciones → botones/lista/numerado
```

## C-08 `widgets`
```python
def clean_theme(theme: dict) -> dict                                                # ValidationError
def publish(widget_id: int, *, by: Agent) -> WidgetConfig                           # version += 1; invalida caché
def public_config(public_key: str) -> tuple[dict, str]                              # (config, etag), cacheado
def frame_ancestors(public_key: str) -> str                                         # cabecera CSP
def origin_allowed(public_key: str, origin: str) -> bool
```

## C-09 `analytics`
```python
class FactLoader(Protocol):
    name: ClassVar[str]
    def extract(self, since: Watermark, *, chunk: int) -> Iterator[list[Row]]
    def load(self, rows: list[Row]) -> Watermark
def run_etl(*, loaders: Sequence[FactLoader] | None = None, chunk: int = 500) -> dict[str, int]
def ensure_dates(start: date, end: date) -> int
def kpis(*, now: datetime | None = None) -> dict                                     # cached()
def series(metric: str, *, bucket: Literal["hour","day"], days: int) -> list[dict]    # cached()
```

## C-10 `conversations.services` (ampliado)
```python
def register_outbound_hook(fn: Callable[[Message], None]) -> None
def open_conversation(*, name: str, email: str = "", phone: str = "", external_id: str = "",
                      channel: "Channel | None" = None, external_thread_id: str = "") -> Conversation
def find_open_by_thread(channel_id: int, thread_id: str) -> Conversation | None
```

## Frontend (TypeScript)
```ts
// support-sdk/v1.ts
export function createV1Client(opts: { baseUrl: string; getToken: () => string | null; fetchImpl?: typeof fetch }): V1Client
interface V1Client { get<T>(path: string, q?: Record<string, string|number>): Promise<T>; send<T>(method: "POST"|"PATCH"|"DELETE", path: string, body?: unknown): Promise<T> }
// support-sdk/embed-protocol.ts
export type EmbedMsg = { t: "ready" } | { t: "resize"; open: boolean } | { t: "unread"; n: number } | { t: "close" } | { t: "preview:config"; config: WidgetConfig }
export function isEmbedMsg(x: unknown): x is EmbedMsg
export function post(target: Window, msg: EmbedMsg, origin: string): void
// consola
export function useVirtualList(opts: { count: number; rowHeight: number; overscan?: number; containerRef: RefObject<HTMLElement> }): { start: number; end: number; padTop: number; padBottom: number }
export function useRealtime(handlers: Partial<Record<"alert"|"metrics"|"queue.changed", (d: unknown) => void>>): void
```
