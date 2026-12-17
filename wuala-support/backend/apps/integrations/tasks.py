"""
Tareas Celery (cola `integrations`) para los temas operativos.

run_operation:      consulta Wuala → valida reglas → corrige o propone corrección.
execute_correction: ejecuta una corrección aprobada por un agente.

Idempotencia (BR-11..BR-14): cada corrección automática tiene
`idempotency_key = corr:{conv}:{seq}:{rule}` y se persiste en `running` ANTES de
llamar a la API (que además recibe el header `Idempotency-Key`). Si un
reintento/redelivery encuentra la corrección en `running`, no se repite la
escritura: se marca `failed` y el caso va a un humano para verificar.

Las llamadas HTTP SIEMPRE van fuera de transacciones; los cambios de estado
de la conversación van en transacciones cortas con la fila bloqueada.
"""

import json
import logging
import time

from celery import shared_task
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.conversations import realtime, services
from apps.conversations.dispatch import escalate_stuck, run_resilient
from apps.conversations.models import Conversation
from apps.knowledge import engine
from apps.knowledge.models import CorrectionRule

from . import handlers, rules
from .models import Correction
from .openapi import IntegrationError, get_wuala_client

log = logging.getLogger(__name__)


def publish_correction(c: Correction):
    realtime.publish(realtime.conv_staff_group(c.conversation_id), "correction.updated", c.as_dict())


def _call(
    conv_id: int, client, operation_id: str, params: dict, body: dict, idempotency_key: str | None = None
) -> dict:
    t0 = time.monotonic()
    try:
        result = client.call(operation_id, params, body or None, idempotency_key=idempotency_key)
    except IntegrationError as exc:
        _step(conv_id, operation_id, ok=False, error=str(exc)[:300])
        raise
    _step(conv_id, operation_id, ok=True, ms=int((time.monotonic() - t0) * 1000))
    return result


def _step(conv_id: int, operation: str, **data):
    conv = Conversation(pk=conv_id)
    services.log_event(conv, "integration.step", step=operation, **data)


def base_facts(conv: Conversation) -> dict:
    return {
        "conversation_id": conv.id,
        "order_id": conv.context.get("order_id"),
        "slot": conv.context.get("slot"),
        "customer": {"name": conv.customer.name, "external_id": conv.customer.external_id},
    }


@shared_task(bind=True, max_retries=2)
def run_operation(self, conversation_id: int, seq: int):
    return run_resilient(
        self,
        lambda: _run_operation(conversation_id, seq),
        on_exhausted=lambda: escalate_stuck(
            conversation_id, seq, "awaiting_operation", "Falla inesperada procesando la operación"
        ),
        label=f"run_operation conv={conversation_id}",
    )


def _run_operation(conversation_id: int, seq: int):
    conv = Conversation.objects.select_related("topic", "customer").get(pk=conversation_id)
    if not engine.is_current(conv, seq, "awaiting_operation"):
        return "stale"
    with get_wuala_client() as client:
        return _operate(conv, seq, client)


def _operate(conv: Conversation, seq: int, client):
    conversation_id = conv.id
    topic = conv.topic

    # 1) Consultar datos en Wuala
    try:
        facts = rules.gather_facts(
            topic,
            base_facts(conv),
            client,
            on_step=lambda op, found: _step(conversation_id, op, ok=True, found=found),
        )
    except IntegrationError as exc:
        _step(conversation_id, "gather_facts", ok=False, error=str(exc)[:300])
        return _finish_escalate(conversation_id, seq, f"Falla consultando Wuala: {exc}")

    # 2) Validar contra las reglas de la base de conocimiento
    rule = rules.evaluate(topic, facts)
    services.log_event(
        Conversation(pk=conversation_id),
        "rules.evaluated",
        rule=rule.name if rule else None,
        action=rule.action if rule else None,
    )
    if rule is None:
        return _finish_escalate(conversation_id, seq, "El caso no cumple ninguna regla de la base de conocimiento")

    message = rules.render(rule.customer_message, facts)

    if rule.action == CorrectionRule.Action.REPLY:
        return _finish(conversation_id, seq, lambda c: engine.deliver_answer(c, message))
    if rule.action == CorrectionRule.Action.REDIRECT:
        return _finish(conversation_id, seq, lambda c: engine.redirect_to_category(c, rule.redirect_category, message))
    if rule.action == CorrectionRule.Action.ESCALATE:
        return _finish_escalate(conversation_id, seq, f"Regla: {rule.name}", pre_message=message)

    # 3) Corrección en la API (idempotente)
    key = f"corr:{conversation_id}:{seq}:{rule.id}"
    existing = Correction.objects.filter(idempotency_key=key).first()
    if existing is not None:
        return _resume_correction(existing, conversation_id, seq, message)

    params = rules.render(rule.params, facts)
    body = rules.render(rule.body, facts)
    correction = Correction(
        conversation_id=conversation_id,
        rule=rule,
        rule_name=rule.name,
        operation_id=rule.operation_id,
        params=params,
        body=body,
        facts=_jsonable(facts),
        customer_message=message,
        idempotency_key=key,
        status=Correction.Status.PROPOSED if rule.requires_approval else Correction.Status.RUNNING,
    )
    try:
        with transaction.atomic():
            correction.save()
    except IntegrityError:  # otro worker la creó en paralelo
        return _resume_correction(Correction.objects.get(idempotency_key=key), conversation_id, seq, message)
    publish_correction(correction)

    if rule.requires_approval:
        return _escalate_for_approval(conversation_id, seq, rule.name)

    try:
        response = _call(conversation_id, client, rule.operation_id, params, body, idempotency_key=key)
        status, error = Correction.Status.EXECUTED, ""
    except IntegrationError as exc:
        response, status, error = {}, Correction.Status.FAILED, str(exc)[:1000]
    _save_result(correction.id, status, response, error)

    if status == Correction.Status.FAILED:
        return _finish_escalate(conversation_id, seq, f"Falló la corrección {rule.operation_id}", priority=2)
    return _finish(conversation_id, seq, lambda c: engine.deliver_answer(c, message, correction_id=correction.id))


def _escalate_for_approval(conversation_id, seq, rule_name):
    return _finish_escalate(
        conversation_id,
        seq,
        f"Corrección pendiente de aprobación: {rule_name}",
        priority=2,
        pre_message="Tu caso cumple las condiciones para la corrección y quedó en validación con un asesor.",
    )


def _resume_correction(c: Correction, conversation_id: int, seq: int, message: str):
    """Redelivery: nunca se repite una escritura ya intentada."""
    if c.status == Correction.Status.EXECUTED:
        return _finish(conversation_id, seq, lambda conv: engine.deliver_answer(conv, message, correction_id=c.id))
    if c.status == Correction.Status.PROPOSED:
        return _escalate_for_approval(conversation_id, seq, c.rule_name)
    if c.status == Correction.Status.RUNNING:
        _save_result(
            c.id,
            Correction.Status.FAILED,
            {},
            "Ejecución interrumpida: verificar en Wuala si la corrección se aplicó antes de reintentar",
            expect=Correction.Status.RUNNING,
        )
    return _finish_escalate(conversation_id, seq, f"Corrección {c.operation_id} sin confirmar", priority=2)


def _save_result(correction_id, status, response, error, *, expect=None) -> Correction | None:
    with transaction.atomic():
        c = Correction.objects.select_for_update(of=("self",)).select_related("decided_by__user").get(pk=correction_id)
        if expect is not None and c.status != expect:
            return None
        c.status, c.response, c.error = status, response, error
        c.executed_at = timezone.now() if status == Correction.Status.EXECUTED else None
        c.save(update_fields=["status", "response", "error", "executed_at"])
        publish_correction(c)
    return c


def _finish(conversation_id, seq, apply):
    with transaction.atomic():
        conv = services.get_conversation(conversation_id, lock=True)
        if not engine.is_current(conv, seq, "awaiting_operation"):
            return "stale"
        apply(conv)
    return "ok"


def _finish_escalate(conversation_id, seq, reason, *, priority=None, pre_message=None):
    def apply(conv):
        services.bot_typing(conv, False)
        if pre_message:
            services.post_bot_message(conv, pre_message)
        services.escalate(conv, reason=reason[:255], priority=priority)

    _finish(conversation_id, seq, apply)
    return "escalated"


def _jsonable(facts: dict) -> dict:
    return json.loads(json.dumps(facts, default=str))


@shared_task(bind=True)
def execute_correction(self, correction_id: int):
    """Ejecuta una corrección que un agente aprobó desde el panel."""
    with transaction.atomic():
        c = Correction.objects.select_for_update().get(pk=correction_id)
        if c.status == Correction.Status.RUNNING:
            # Redelivery tras una caída a mitad de la llamada: no se repite la escritura.
            orphan = True
        elif c.status != Correction.Status.APPROVED:
            return "skip"
        else:
            orphan = False
            c.status = Correction.Status.RUNNING
            if not c.idempotency_key:
                c.idempotency_key = f"corr:approved:{c.id}"
            c.save(update_fields=["status", "idempotency_key"])
            publish_correction(c)

    if orphan:
        error = "Ejecución interrumpida: verificar en Wuala si la corrección se aplicó antes de reintentar"
        response, status = {}, Correction.Status.FAILED
    else:
        try:
            with get_wuala_client() as client:
                response = _call(c.conversation_id, client, c.operation_id, c.params, c.body, c.idempotency_key)
            status, error = Correction.Status.EXECUTED, ""
        except IntegrationError as exc:
            response, status, error = {}, Correction.Status.FAILED, str(exc)[:1000]

    with transaction.atomic():
        c = _save_result(correction_id, status, response, error, expect=Correction.Status.RUNNING)
        if c is None:
            return "skip"
        conv = services.get_conversation(c.conversation_id, lock=True)
        if status == Correction.Status.EXECUTED:
            services.post_bot_message(conv, c.customer_message or "La corrección fue aplicada ✅")
            note = f"✅ Corrección «{c.rule_name}» ejecutada ({c.operation_id})."
        else:
            note = f"❌ Falló la corrección «{c.rule_name}»: {error}"
        services.post_internal_note(conv, note)
        transaction.on_commit(lambda: handlers.correction_finished(c))  # amendment-1: contratos
    return status


# ============================================================ amendment-1: webhook (U1)
# Cola `ingest` (process/requeue/purge) y `callbacks` (deliver_callback): AD-09.


def _platform(key: str):
    from django.conf import settings

    return settings.INTEGRATION_PLATFORM[key]


def _process(request_id: int) -> str:
    """Un intento. Los transitorios se propagan (run_resilient reintenta); el resto cierra el pedido."""
    from . import handlers, inbox
    from .models import InboundRequest
    from .resilience import CircuitOpen, TransientError

    req = inbox.claim(request_id)
    if req is None:
        return "skipped"
    spec = handlers.get(req.type)
    failed = InboundRequest.Status.FAILED
    if spec is None:
        inbox.finish(req.id, status=failed, error_code="unknown_type", error=f"type sin handler: {req.type}")
        return "failed"
    try:
        outcome = spec.fn(req)
    except (TransientError, CircuitOpen):
        raise
    except handlers.PermanentError as exc:
        inbox.finish(req.id, status=failed, error_code=exc.code, error=exc.message)
        return "failed"
    except Exception as exc:  # error no previsto: se cierra (no se reintenta un bug) y queda en el log
        log.exception("process_inbound %s: error inesperado", req.public_id)
        inbox.finish(req.id, status=failed, error_code="internal_error", error=type(exc).__name__)
        return "failed"
    if isinstance(outcome, handlers.Pending):
        inbox.defer(req.id, outcome.result)
        return "pending_approval"
    inbox.finish(req.id, status=InboundRequest.Status.DONE, result=outcome)
    return "done"


def _process_exhausted(request_id: int) -> None:
    from apps.alerts import services as alerts

    from . import inbox
    from .models import InboundRequest

    req = inbox.finish(
        request_id,
        status=InboundRequest.Status.FAILED,
        error_code="upstream_unavailable",
        error="Reintentos agotados ante fallas transitorias",
    )
    if req is not None:
        alerts.raise_alert(
            "inbound.upstream_unavailable",
            severity="warning",
            source=f"integration:{req.integration_id}",
            message=f"Pedido {req.type} falló tras reintentos (upstream no disponible).",
            data={"request_id": str(req.public_id), "type": req.type},
        )


@shared_task(bind=True)
def process_inbound(self, request_id: int):
    from .resilience import CircuitOpen, TransientError

    return run_resilient(
        self,
        lambda: _process(request_id),
        on_exhausted=lambda: _process_exhausted(request_id),
        label=f"process_inbound req={request_id}",
        retries=int(_platform("PROCESS_RETRIES")),
        base=float(_platform("PROCESS_RETRY_BASE_S")),
        cap=float(_platform("PROCESS_RETRY_CAP_S")),
        retry_on=(TransientError, CircuitOpen),
    )


def _callback_done(request_id: int, status: str, *, reason: str = "") -> None:
    from apps.alerts import services as alerts

    from .models import InboundRequest

    InboundRequest.objects.filter(pk=request_id).update(callback_status=status)
    if status == InboundRequest.CallbackStatus.EXHAUSTED:
        req = InboundRequest.objects.only("integration_id", "public_id").get(pk=request_id)
        alerts.raise_alert(
            "callback.exhausted",
            severity="warning",
            source=f"integration:{req.integration_id}",
            message="No se pudo entregar el callback; el resultado sigue disponible por GET.",
            data={"request_id": str(req.public_id), "reason": reason[:200]},
        )


def _deliver(request_id: int) -> str:
    from django.db.models import F

    from . import callbacks
    from .models import InboundRequest

    req = InboundRequest.objects.select_related("integration").filter(pk=request_id).first()
    if req is None or req.callback_status != InboundRequest.CallbackStatus.PENDING:
        return "skipped"
    InboundRequest.objects.filter(pk=request_id).update(callback_attempts=F("callback_attempts") + 1)
    try:
        callbacks.post_signed(req)
    except (callbacks.UnsafeURL, callbacks.CallbackRejected) as exc:
        log.warning("callback %s rechazado: %s", req.public_id, exc)
        _callback_done(request_id, InboundRequest.CallbackStatus.EXHAUSTED, reason=str(exc))
        return "exhausted"
    _callback_done(request_id, InboundRequest.CallbackStatus.DELIVERED)
    return "delivered"


@shared_task(bind=True)
def deliver_callback(self, request_id: int):
    from .models import InboundRequest
    from .resilience import TransientError

    return run_resilient(
        self,
        lambda: _deliver(request_id),
        on_exhausted=lambda: _callback_done(
            request_id, InboundRequest.CallbackStatus.EXHAUSTED, reason="reintentos agotados"
        ),
        label=f"deliver_callback req={request_id}",
        retries=int(_platform("CALLBACK_RETRIES")),
        base=float(_platform("CALLBACK_RETRY_BASE_S")),
        cap=float(_platform("CALLBACK_RETRY_CAP_S")),
        retry_on=(TransientError,),
    )


@shared_task
def requeue_stale_inbound() -> int:
    """BR-WH-11: reencola los `accepted` viejos (broker caído al aceptar)."""
    from . import inbox, ingest

    ids = inbox.stale_accepted()
    sent = sum(1 for request_id in ids if ingest.enqueue(request_id))
    if ids:
        log.info("requeue_stale_inbound: %s reencolados de %s", sent, len(ids))
    return sent


@shared_task
def purge_integration_data() -> dict:
    """BR-RT-01/02: retención de pedidos (30 días) y de alertas resueltas (90 días)."""
    from apps.alerts import services as alerts

    from . import inbox

    purged = inbox.purge()
    alerts_deleted = alerts.purge_resolved(days=int(_platform("ALERT_RETENTION_DAYS")))
    return {"inbound": purged, "alerts": alerts_deleted}
