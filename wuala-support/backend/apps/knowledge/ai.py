"""
"IA + Base de conocimiento".

1. Recupera el artículo más relevante del tema (ranking por palabras clave
   contra lo que escribió el cliente).
2. Redacta la respuesta:
   - AI_PROVIDER=kb        → devuelve el artículo tal cual (sin costo, determinista).
   - AI_PROVIDER=anthropic → un LLM redacta usando SOLO el artículo como fuente.
   Si el LLM falla, se cae al texto del artículo: el cliente nunca se queda sin respuesta.
"""

from __future__ import annotations

import logging
import re

import httpx
from django.conf import settings

from apps.integrations.resilience import (
    CircuitBreaker,
    CircuitOpen,
    IntegrationError,
    RateLimiter,
    TransientError,
    bulkhead_for,
    guarded_call,
    parse_retry_after,
    retry_reads,
)

from .engine import normalize
from .models import Article, Topic

log = logging.getLogger(__name__)
WORD_RE = re.compile(r"[a-z0-9ñ]{3,}")


def _tokens(text: str) -> set[str]:
    return set(WORD_RE.findall(normalize(text)))


def search(topic: Topic, query: str) -> Article | None:
    articles = list(topic.articles.filter(is_active=True))
    if not articles:
        return None
    q = _tokens(query)

    def score(a: Article) -> int:
        kw = {normalize(k) for k in a.keyword_set()}
        return 3 * len(q & kw) + len(q & _tokens(a.title + " " + a.body))

    return max(articles, key=score)


SYSTEM_PROMPT = (
    "Eres el asistente de soporte de Wuala. Responde en español, en tono cercano y claro, "
    "en máximo 120 palabras. Usa EXCLUSIVAMENTE la información del artículo de la base de "
    "conocimiento. Si el artículo no responde la duda, dilo y sugiere hablar con un asesor. "
    "No inventes datos, montos, fechas ni políticas."
)


def compose(article: Article | None, topic: Topic, customer_text: str) -> tuple[str, dict]:
    if article is None:
        return (
            f"Aún no tengo información publicada sobre «{topic.name}». Si quieres, te comunico con un asesor.",
            {"source": None},
        )
    meta = {"source": {"article_id": article.id, "title": article.title}}
    cfg = settings.AI
    if cfg["PROVIDER"] == "anthropic" and cfg["API_KEY"]:
        try:
            return _anthropic(article, topic, customer_text, cfg), meta | {"ai": cfg["MODEL"]}
        except CircuitOpen:
            log.warning("Proveedor de IA con circuito abierto; se usa el artículo directo")
        except Exception:  # noqa: BLE001 - degradación controlada
            log.exception("Fallo del proveedor de IA; se usa el artículo directo")
    return article.body, meta


def _breaker() -> CircuitBreaker:
    icfg = settings.INTEGRATIONS
    return CircuitBreaker("anthropic", failures=icfg["CB_FAILURES"], cooldown=icfg["CB_COOLDOWN_SECONDS"])


def _anthropic(article: Article, topic: Topic, customer_text: str, cfg: dict) -> str:
    """
    Llamada al LLM con timeout, límite de tasa, circuit breaker y reintento acotado
    (sin efectos secundarios: repetirla es seguro). Presupuesto total < barrido de 60 s.
    """
    breaker = _breaker()
    limiter = RateLimiter("anthropic", cfg.get("RATE", "5/s"))
    bulkhead = bulkhead_for("anthropic")
    icfg = settings.INTEGRATIONS

    def request() -> httpx.Response:
        try:
            with httpx.Client(timeout=httpx.Timeout(cfg["TIMEOUT"])) as http:
                return _anthropic_request(http, article, topic, customer_text, cfg)
        except httpx.HTTPError as exc:
            breaker.on_failure()
            raise TransientError(f"anthropic: {type(exc).__name__}") from exc

    def attempt() -> str:
        resp = guarded_call(breaker, limiter, bulkhead, request)
        if resp.status_code == 429 or resp.status_code >= 500:
            breaker.on_failure()
            raise TransientError(
                f"anthropic: HTTP {resp.status_code}", retry_after=parse_retry_after(resp.headers.get("Retry-After"))
            )
        breaker.on_success()
        if resp.status_code >= 400:  # 4xx: error de configuración/petición, no se reintenta
            raise IntegrationError(f"anthropic: HTTP {resp.status_code}")
        return "".join(b.get("text", "") for b in resp.json().get("content", [])).strip()

    return retry_reads(
        attempt,
        retries=int(cfg.get("RETRIES", 1)),
        base=float(icfg.get("RETRY_BASE_SECONDS", 0.5)),
        cap=float(icfg.get("RETRY_MAX_SECONDS", 5)),
    )


def _anthropic_request(http: httpx.Client, article: Article, topic: Topic, customer_text: str, cfg: dict):
    return http.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": cfg["API_KEY"],
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": cfg["MODEL"],
            "max_tokens": 400,
            "system": SYSTEM_PROMPT,
            "messages": [
                {
                    "role": "user",
                    "content": (
                        f"Tema: {topic.category.name} / {topic.name}\n\n"
                        f"Artículo «{article.title}»:\n{article.body}\n\n"
                        f"Mensaje del usuario: {customer_text or '(eligió el tema en el menú)'}"
                    ),
                }
            ],
        },
    )
