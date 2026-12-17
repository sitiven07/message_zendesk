"""Tareas de alertas (cola `callbacks`). Es idempotente: el aviso a Slack lo acota la ventana de
silencio (`notified_at`) de cada alerta; un id inexistente se ignora."""

from celery import shared_task
from django.conf import settings

from apps.conversations.dispatch import run_resilient
from apps.integrations.resilience import IntegrationError

from . import notify
from .models import Alert


@shared_task(bind=True, ignore_result=True, max_retries=3)
def send_slack(self, alert_id: int):
    """Envía la alerta a Slack (cola `callbacks`). Agotado: solo log (sin alertar sobre alertas)."""
    alert = Alert.objects.filter(pk=alert_id).first()
    if alert is None:
        return "missing"
    platform = settings.INTEGRATION_PLATFORM
    return run_resilient(
        self,
        lambda: notify.post_to_slack(alert),
        on_exhausted=lambda: None,
        label=f"slack alerta {alert_id}",
        retries=3,
        base=float(platform["CALLBACK_RETRY_BASE_S"]),
        cap=float(platform["CALLBACK_RETRY_CAP_S"]),
        retry_on=(IntegrationError,),
    )
