"""Tareas asíncronas: reintento → escalamiento, idempotencia de correcciones, barrido y broker caído."""

from datetime import timedelta

import httpx
import pytest
from django.utils import timezone
from kombu.exceptions import OperationalError

from apps.conversations import services
from apps.conversations.models import Conversation
from apps.conversations.tasks import escalate_stuck_conversations
from apps.integrations import mock_transport as mt
from apps.integrations import services as corrections
from apps.integrations.models import Correction
from apps.integrations.tasks import execute_correction, run_operation
from apps.knowledge import tasks as kb_tasks

from .conftest import say

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def writes(monkeypatch):
    """Cuenta las escrituras (POST) que llegan a la API Wuala simulada."""
    seen: list[httpx.Request] = []

    def counting():
        def handler(request):
            if request.method != "GET":
                seen.append(request)
            return mt._handler(request)

        return httpx.MockTransport(handler)

    monkeypatch.setattr(mt, "mock_transport", counting)
    return seen


def open_conv():
    return services.open_conversation(name="Ana Test", email="a@test.co")


def to_cancel(conv, order="wu-1235"):
    say(conv, "2")
    say(conv, "Cancelación de pedido", "topic:cancelacion-pedido")
    return say(conv, order)


def rewind(conv, state="awaiting_operation"):
    """Simula una reentrega: el caso vuelve al paso de espera con el mismo seq."""
    seq = conv.context["seq"]
    Conversation.objects.filter(pk=conv.pk).update(bot_state=state, status=Conversation.Status.BOT)
    return seq


# ------------------------------------------------------------------ IA
def test_ai_failure_retries_then_escalates(seeded, monkeypatch):
    calls = []

    def boom(*a, **k):
        calls.append(1)
        raise RuntimeError("LLM caído")

    monkeypatch.setattr(kb_tasks.ai, "compose", boom)
    conv = open_conv()
    say(conv, "Técnica", "cat:tecnica")
    say(conv, "2")
    assert len(calls) == 3  # 1 + 2 reintentos
    assert conv.status == Conversation.Status.QUEUED
    assert "respuesta automática" in conv.escalation_reason


def test_unexpected_operation_error_escalates(seeded, monkeypatch):
    monkeypatch.setattr("apps.integrations.tasks.rules.evaluate", lambda *a: 1 / 0)
    conv = to_cancel(open_conv())
    assert conv.status == Conversation.Status.QUEUED
    assert "Falla inesperada" in conv.escalation_reason


# ------------------------------------------------------------------ idempotencia
def test_correction_sends_idempotency_key(seeded, writes):
    conv = to_cancel(open_conv())
    c = Correction.objects.get(conversation=conv)
    assert c.status == Correction.Status.EXECUTED
    assert c.idempotency_key == f"corr:{conv.id}:{conv.context['seq']}:{c.rule_id}"
    assert [r.headers["Idempotency-Key"] for r in writes] == [c.idempotency_key]


def test_redelivery_does_not_write_twice(seeded, writes):
    conv = to_cancel(open_conv())
    seq = rewind(conv)
    assert run_operation.apply(args=[conv.id, seq]).get() == "ok"
    assert len(writes) == 1
    assert Correction.objects.filter(conversation=conv).count() == 1
    conv.refresh_from_db()
    assert conv.bot_state == "ask_resolved"


def test_orphan_running_correction_fails_and_escalates(seeded, writes):
    conv = to_cancel(open_conv())
    Correction.objects.filter(conversation=conv).update(status=Correction.Status.RUNNING)
    seq = rewind(conv)
    assert run_operation.apply(args=[conv.id, seq]).get() == "escalated"
    c = Correction.objects.get(conversation=conv)
    assert c.status == Correction.Status.FAILED and "interrumpida" in c.error
    assert len(writes) == 1  # no se repitió la escritura
    conv.refresh_from_db()
    assert conv.status == Conversation.Status.QUEUED


def test_execute_correction_orphan_is_not_rewritten(seeded, agent, writes):
    conv = open_conv()
    say(conv, "2")
    say(conv, "1")
    say(conv, "WU-1234")  # requiere aprobación
    c = Correction.objects.get(conversation=conv)
    Correction.objects.filter(pk=c.id).update(status=Correction.Status.RUNNING)
    assert execute_correction.apply(args=[c.id]).get() == Correction.Status.FAILED
    assert writes == []
    assert conv.messages.filter(visibility="internal", body__contains="Falló la corrección").exists()


# ------------------------------------------------------------------ barrido
def test_stuck_sweep_escalates_only_old_cases(seeded, settings):
    settings.SUPPORT = {**settings.SUPPORT, "STUCK_ESCALATE_SECONDS": 60}
    old, fresh = open_conv(), open_conv()
    Conversation.objects.filter(pk__in=[old.pk, fresh.pk]).update(bot_state="awaiting_ai")
    Conversation.objects.filter(pk=old.pk).update(updated_at=timezone.now() - timedelta(seconds=61))
    assert escalate_stuck_conversations() == 1
    old.refresh_from_db()
    fresh.refresh_from_db()
    assert old.status == Conversation.Status.QUEUED and "Tiempo de espera" in old.escalation_reason
    assert fresh.status == Conversation.Status.BOT and fresh.bot_state == "awaiting_ai"


# ------------------------------------------------------------------ broker caído
def test_broker_down_escalates_instead_of_failing(seeded, monkeypatch):
    def down(*a, **k):
        raise OperationalError("[WinError 10061] conexión rechazada")

    monkeypatch.setattr(kb_tasks.generate_ai_answer, "apply_async", down)
    conv = open_conv()
    say(conv, "Técnica", "cat:tecnica")
    say(conv, "2")  # no debe lanzar excepción al cliente
    assert conv.status == Conversation.Status.QUEUED
    assert "no disponible" in conv.escalation_reason


def test_broker_down_on_approval_returns_to_proposed(seeded, agent, monkeypatch):
    conv = open_conv()
    say(conv, "2")
    say(conv, "1")
    say(conv, "WU-1234")
    c = Correction.objects.get(conversation=conv)

    def down(*a, **k):
        raise OperationalError("broker caído")

    monkeypatch.setattr(execute_correction, "apply_async", down)
    corrections.approve(c.id, agent)
    c.refresh_from_db()
    assert c.status == Correction.Status.PROPOSED and c.decided_by is None
    assert conv.messages.filter(visibility="internal", body__contains="No se pudo encolar").exists()
