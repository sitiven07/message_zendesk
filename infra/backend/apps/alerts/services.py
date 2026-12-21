"""
Fachada de alertas (C-06, BR-AL-01..06).

- raise_alert(): una sola alerta no resuelta por huella; las repeticiones solo
  incrementan `count`. Notifica por WS (siempre) y Slack (warning+ fuera de la
  ventana de silencio, si hay URL configurada).
- resolve_condition(): cierre automático de alertas de condición (circuito,
  broker, saturación, casos atascados) cuando la condición desaparece.
"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import Alert

log = logging.getLogger(__name__)
audit = logging.getLogger("audit")

MAX_DATA_BYTES = 4096
UNRESOLVED = (Alert.Status.OPEN, Alert.Status.ACKED)


class AlertNotFound(Exception):
    pass


def fingerprint_for(kind: str, source: str) -> str:
    return hashlib.sha256(f"{kind}:{source}".encode()).hexdigest()


def _bounded(data: dict | None) -> dict:
    """BR-AL-06: datos acotados a 4 KB (nunca payloads completos)."""
    if not data:
        return {}
    raw = json.dumps(data, default=str, ensure_ascii=False)
    if len(raw.encode()) <= MAX_DATA_BYTES:
        return json.loads(raw)
    return {"truncated": True, "keys": sorted(str(k) for k in data)[:50]}


def _should_notify_slack(alert: Alert, now) -> bool:
    platform = settings.INTEGRATION_PLATFORM
    if not platform.get("SLACK_ALERT_WEBHOOK_URL"):
        return False
    if Alert.SEVERITY_RANK[alert.severity] < Alert.SEVERITY_RANK[Alert.Severity.WARNING]:
        return False
    if alert.kind == "broker.down":
        return False  # con el broker caído no se puede encolar el envío (evita bucles)
    silence = timedelta(seconds=int(platform.get("ALERT_SILENCE_S", 300)))
    return alert.notified_at is None or now - alert.notified_at >= silence


def _after_commit(alert: Alert, *, slack: bool) -> None:
    from . import notify

    notify.broadcast(alert)
    if slack:
        transaction.on_commit(lambda: notify.enqueue_slack(alert.id))


def raise_alert(
    kind: str,
    *,
    severity: str,
    source: str,
    message: str,
    data: dict | None = None,
    fingerprint: str | None = None,
    auto_resolvable: bool = False,
) -> Alert:
    fp = fingerprint or fingerprint_for(kind, source)
    now = timezone.now()
    with transaction.atomic():
        alert = Alert.objects.select_for_update().filter(fingerprint=fp, status__in=UNRESOLVED).first()
        if alert is None:
            try:
                with transaction.atomic():
                    alert = Alert.objects.create(
                        fingerprint=fp,
                        kind=kind[:40],
                        severity=severity,
                        source=source[:80],
                        message=message[:300],
                        data=_bounded(data),
                        auto_resolvable=auto_resolvable,
                        first_seen=now,
                        last_seen=now,
                    )
            except IntegrityError:  # carrera: otro proceso la creó; se trata como repetición
                alert = Alert.objects.select_for_update().get(fingerprint=fp, status__in=UNRESOLVED)
                _repeat(alert, severity, message, now)
        else:
            _repeat(alert, severity, message, now)
        slack = _should_notify_slack(alert, now)
        if slack:
            alert.notified_at = now
            alert.save(update_fields=["notified_at"])
        _after_commit(alert, slack=slack)
    return alert


def _repeat(alert: Alert, severity: str, message: str, now) -> None:
    alert.count += 1
    alert.last_seen = now
    alert.message = message[:300]
    fields = ["count", "last_seen", "message"]
    if Alert.SEVERITY_RANK[severity] > Alert.SEVERITY_RANK[alert.severity]:
        alert.severity = severity
        fields.append("severity")
        if alert.status == Alert.Status.ACKED:  # escaló: vuelve a pedir atención
            alert.status = Alert.Status.OPEN
            fields.append("status")
    alert.save(update_fields=fields)


def ack(alert_id: int, *, by) -> Alert:
    with transaction.atomic():
        alert = _locked(alert_id)
        if alert.status == Alert.Status.OPEN:
            alert.status = Alert.Status.ACKED
            alert.acked_by = by
            alert.acked_at = timezone.now()
            alert.save(update_fields=["status", "acked_by", "acked_at"])
            audit.info("alerta reconocida", extra={"alert_id": alert.id, "agent_id": getattr(by, "id", None)})
            _after_commit(alert, slack=False)
    return alert


def resolve(alert_id: int, *, by=None) -> Alert:
    with transaction.atomic():
        alert = _locked(alert_id)
        if alert.status != Alert.Status.RESOLVED:
            _close(alert, by)
            audit.info("alerta resuelta", extra={"alert_id": alert.id, "agent_id": getattr(by, "id", None)})
    return alert


def resolve_condition(kind: str, source: str, *, fingerprint: str | None = None) -> int:
    """BR-AL-04: cierra la alerta auto-resolvable de esa condición, si está abierta."""
    fp = fingerprint or fingerprint_for(kind, source)
    closed = 0
    with transaction.atomic():
        for alert in Alert.objects.select_for_update().filter(
            fingerprint=fp, status__in=UNRESOLVED, auto_resolvable=True
        ):
            _close(alert, None)
            closed += 1
    if closed:
        log.info("Alerta %s/%s resuelta automáticamente", kind, source)
    return closed


def _close(alert: Alert, by) -> None:
    alert.status = Alert.Status.RESOLVED
    alert.resolved_by = by
    alert.resolved_at = timezone.now()
    alert.save(update_fields=["status", "resolved_by", "resolved_at"])
    _after_commit(alert, slack=False)


def _locked(alert_id: int) -> Alert:
    try:
        return Alert.objects.select_for_update().get(pk=alert_id)
    except Alert.DoesNotExist as exc:
        raise AlertNotFound(alert_id) from exc


def purge_resolved(*, days: int, batch: int = 500) -> int:
    """BR-RT-02: borra alertas resueltas antiguas, por lotes (sin cargar objetos)."""
    limit = timezone.now() - timedelta(days=days)
    total = 0
    while True:
        ids = list(
            Alert.objects.filter(status=Alert.Status.RESOLVED, resolved_at__lt=limit).values_list("id", flat=True)[
                :batch
            ]
        )
        if not ids:
            return total
        total += Alert.objects.filter(id__in=ids).delete()[0]
