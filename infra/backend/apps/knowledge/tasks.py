from celery import shared_task
from django.db import transaction

from apps.conversations.dispatch import escalate_stuck, run_resilient
from apps.conversations.models import Conversation, Message
from apps.conversations.services import get_conversation

from . import ai, engine


@shared_task(bind=True, max_retries=2)
def generate_ai_answer(self, conversation_id: int, seq: int):
    """Cola `ai`: busca en la base de conocimiento y redacta la respuesta.

    Fallas inesperadas: reintenta (máx TASK_MAX_RETRIES con backoff) y luego escala.
    """
    return run_resilient(
        self,
        lambda: _generate(conversation_id, seq),
        on_exhausted=lambda: escalate_stuck(
            conversation_id, seq, "awaiting_ai", "No fue posible generar la respuesta automática"
        ),
        label=f"generate_ai_answer conv={conversation_id}",
    )


def _generate(conversation_id: int, seq: int) -> str:
    conv = Conversation.objects.select_related("topic__category").get(pk=conversation_id)
    if not engine.is_current(conv, seq, "awaiting_ai"):
        return "stale"
    recent = (
        Message.objects.filter(conversation_id=conversation_id, sender_type=Message.Sender.CUSTOMER)
        .order_by("-id")
        .values_list("body", flat=True)[:5]
    )
    query = " ".join(recent)
    article = ai.search(conv.topic, query)
    # Lo lento (LLM) va FUERA de la transacción para no retener bloqueos.
    text, meta = ai.compose(article, conv.topic, query)

    with transaction.atomic():
        conv = get_conversation(conversation_id, lock=True)
        if not engine.is_current(conv, seq, "awaiting_ai"):
            return "stale"
        engine.deliver_answer(conv, text, **meta)
    return "ok"
