"""Notificación de alertas: WS a la consola (siempre) y Slack (opcional, cola `callbacks`)."""

from __future__ import annotations

import logging

import httpx
from django.conf import settings

from apps.conversations import realtime

from .models import Alert

log = logging.getLogger(__name__)

SLACK_EMOJI = {"info": ":information_source:", "warning": ":warning:", "critical": ":rotating_light:"}


def broadcast(alert: Alert) -> None:
    """Evento WS `alert` a todos los agentes (un único group_send, tras el commit)."""
    realtime.publish(realtime.AGENTS_GROUP, "alert", alert.as_event())


def enqueue_slack(alert_id: int) -> None:
    from apps.conversations.dispatch import safe_delay

    from .tasks import send_slack

    safe_delay(send_slack, alert_id, queue="callbacks")


def slack_payload(alert: Alert) -> dict:
    count = f" (×{alert.count})" if alert.count > 1 else ""
    return {
        "text": f"{SLACK_EMOJI.get(alert.severity, '')} [{alert.severity.upper()}] {alert.kind}{count}: "
        f"{alert.message} — origen: {alert.source}"
    }


def post_to_slack(alert: Alert, *, client: httpx.Client | None = None) -> None:
    """POST al webhook de Slack con breaker → rate → bulkhead → HTTP con timeout (INT-OUT)."""
    from apps.integrations.resilience import TransientError, for_provider, guarded_call

    url = settings.INTEGRATION_PLATFORM.get("SLACK_ALERT_WEBHOOK_URL")
    if not url:
        return
    limiter, breaker, bulkhead = for_provider("slack")
    timeout = float(settings.INTEGRATION_PLATFORM.get("CALLBACK_TIMEOUT_S", 5))
    http = client or httpx.Client(timeout=httpx.Timeout(timeout))

    def request() -> httpx.Response:
        try:
            return http.post(url, json=slack_payload(alert), timeout=timeout)
        except httpx.HTTPError as exc:
            breaker.on_failure()
            raise TransientError(f"slack: {type(exc).__name__}") from exc

    try:
        resp = guarded_call(breaker, limiter, bulkhead, request)
    finally:
        if client is None:
            http.close()
    if resp.status_code == 429 or resp.status_code >= 500:
        breaker.on_failure()
        raise TransientError(f"slack: HTTP {resp.status_code}")
    breaker.on_success()
    if resp.status_code >= 400:
        log.error("Slack rechazó la alerta %s: HTTP %s", alert.id, resp.status_code)
