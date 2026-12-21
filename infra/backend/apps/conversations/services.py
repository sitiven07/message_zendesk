"""
Capa de servicios: única puerta para cambiar el estado de una conversación.

Consumers (WebSocket), vistas REST y tareas Celery llaman aquí. Cada función:
  1. valida y escribe en BD dentro de una transacción,
  2. publica los eventos en tiempo real *después* del commit,
  3. dispara tareas Celery con on_commit (nunca antes de que exista el dato).
"""

from __future__ import annotations

import logging

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.models import Agent

from . import realtime
from .models import Conversation, ConversationEvent, Customer, Message
from .serializers import conversation_dict, event_dict, message_dict

log = logging.getLogger(__name__)


class ServiceError(Exception):
    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code
        self.message = message or code


CONV_RELATED = ("customer", "category", "topic", "assigned_agent__user", "channel")


def get_conversation(conversation_id, *, lock: bool = False) -> Conversation:
    qs = Conversation.objects.select_related(*CONV_RELATED)
    if lock:
        # `of=("self",)` evita bloquear filas de tablas relacionadas (y es
        # obligatorio en Postgres con joins nulos).
        qs = qs.select_for_update(of=("self",))
    try:
        return qs.get(pk=conversation_id)
    except Conversation.DoesNotExist as exc:
        raise ServiceError("not_found", "Conversación no encontrada") from exc


# ---------------------------------------------------------------- publicación
def publish_conversation(conv: Conversation):
    """Notifica cambio de estado a cliente (vista reducida) y agentes."""
    realtime.publish(realtime.conv_public_group(conv.id), "conversation.updated", conversation_dict(conv, staff=False))
    staff = conversation_dict(conv)
    realtime.publish(realtime.conv_staff_group(conv.id), "conversation.updated", staff)
    realtime.publish(realtime.AGENTS_GROUP, "queue.changed", staff)


def log_event(conv: Conversation, kind: str, **data) -> ConversationEvent:
    ev = ConversationEvent.objects.create(conversation=conv, kind=kind, data=data)
    realtime.publish(
        realtime.conv_staff_group(conv.id), "conversation.event", event_dict(ev) | {"conversation_id": conv.id}
    )
    return ev


# ---------------------------------------------------------------- hooks de salida (U2)
_PUBLIC_MESSAGE_HOOKS: list = []
_HOOK_SENDERS = (Message.Sender.BOT, Message.Sender.AGENT)


def on_public_message(hook) -> None:
    """
    Registra `hook(message)`, invocado tras el commit por cada mensaje público NUEVO del bot o
    de un agente (BR-OUT-02). El núcleo no conoce los canales: omnichannel se suscribe aquí.
    """
    if hook not in _PUBLIC_MESSAGE_HOOKS:
        _PUBLIC_MESSAGE_HOOKS.append(hook)


def _fire_public_message(msg: Message) -> None:
    for hook in list(_PUBLIC_MESSAGE_HOOKS):
        try:
            hook(msg)
        except Exception:  # noqa: BLE001 - un hook nunca rompe la conversación
            log.exception("Hook de mensaje público falló (msg=%s)", msg.id)


def _store_message(conv: Conversation, **fields) -> tuple[Message, bool]:
    """Guarda el mensaje; si `client_msg_id` ya existe devuelve el original (idempotente)."""
    client_msg_id = fields.get("client_msg_id")
    if client_msg_id:
        existing = Message.objects.filter(conversation=conv, client_msg_id=client_msg_id).first()
        if existing:
            return existing, False
    try:
        with transaction.atomic():
            msg = Message.objects.create(conversation=conv, **fields)
    except IntegrityError:  # carrera entre dos reintentos idénticos
        return Message.objects.get(conversation=conv, client_msg_id=client_msg_id), False
    now = msg.created_at
    Conversation.objects.filter(pk=conv.pk).update(last_message_at=now, updated_at=now)
    conv.last_message_at = now
    data = message_dict(msg)
    group = (
        realtime.conv_staff_group(conv.id)
        if msg.visibility == Message.Visibility.INTERNAL
        else realtime.conv_public_group(conv.id)
    )
    realtime.publish(group, "message.new", data)
    if (
        _PUBLIC_MESSAGE_HOOKS
        and conv.channel_id
        and msg.visibility == Message.Visibility.PUBLIC
        and msg.sender_type in _HOOK_SENDERS
    ):
        transaction.on_commit(lambda: _fire_public_message(msg))
    return msg, True


def post_bot_message(conv: Conversation, body: str, *, options: list[dict] | None = None, **payload) -> Message:
    if options:
        payload["options"] = options
    msg, _ = _store_message(conv, sender_type=Message.Sender.BOT, body=body, payload=payload)
    return msg


def post_system_message(conv: Conversation, body: str, *, internal: bool = False) -> Message:
    msg, _ = _store_message(
        conv,
        sender_type=Message.Sender.SYSTEM,
        body=body,
        visibility=Message.Visibility.INTERNAL if internal else Message.Visibility.PUBLIC,
    )
    return msg


def post_internal_note(conv: Conversation, body: str) -> Message:
    """Nota interna visible solo para el equipo (API pública para otros módulos)."""
    return post_system_message(conv, body, internal=True)


def bot_typing(conv: Conversation, is_typing: bool = True):
    realtime.publish(
        realtime.conv_public_group(conv.id), "typing", {"role": "bot", "name": "Wuala Bot", "is_typing": is_typing}
    )


# ---------------------------------------------------------------- cliente
@transaction.atomic
def open_conversation(
    *,
    name: str,
    email: str = "",
    phone: str = "",
    external_id: str = "",
    context: dict | None = None,
    start_bot: bool = True,
    channel=None,
    external_thread_id: str = "",
    customer: Customer | None = None,
) -> Conversation:
    """
    `context` y `start_bot` son aditivos (U1): un caso abierto por integración no pasa por el bot.
    `channel`, `external_thread_id` y `customer` son aditivos (U2): un canal externo reutiliza
    el cliente de su número (BR-IN-07).
    """
    from apps.knowledge import engine

    if customer is None:
        customer = Customer.objects.create(
            name=name, email=email or "", phone=phone or "", external_id=external_id or ""
        )
    conv = Conversation.objects.create(
        customer=customer,
        last_message_at=timezone.now(),
        context=dict(context or {}),
        channel=channel,
        external_thread_id=external_thread_id[:64],
    )
    log_event(conv, "conversation.opened")
    if start_bot:
        engine.start(conv)
    publish_conversation(conv)
    return conv


def find_thread_conversation(channel_id: int, thread_id: str) -> Conversation | None:
    """
    BR-IN-07: conversación que recibe un mensaje de un hilo externo.
    Abierta → esa; resuelta esperando CSAT → esa (el bot lo toma como calificación);
    en otro caso None (el llamador abre una nueva).
    """
    last = (
        Conversation.objects.filter(channel_id=channel_id, external_thread_id=thread_id)
        .order_by("-id")
        .only("id", "status", "bot_state")
        .first()
    )
    if last is None:
        return None
    if last.status in Conversation.OPEN_STATUSES:
        return last
    if last.status == Conversation.Status.RESOLVED and last.bot_state == "csat":
        return last
    return None


def find_customer(external_id: str) -> Customer | None:
    """Cliente existente por id externo (canal + número), para reutilizarlo (Q1)."""
    return Customer.objects.filter(external_id=external_id).order_by("-id").first() if external_id else None


IDENTITY_FIELDS = ("name", "email", "external_id")


@transaction.atomic
def update_customer_identity(conversation_id, *, name: str = "", email: str = "", external_id: str = "") -> Customer:
    """
    BR-WG-07: datos que pasa la página anfitriona (`WualaSupport.identify`). Quedan marcados
    como NO verificados (`context.identity_verified = false`) y nunca otorgan permisos.
    """
    conv = get_conversation(conversation_id, lock=True)
    customer = conv.customer
    changed = []
    for field, value in (("name", name), ("email", email), ("external_id", external_id)):
        if value and getattr(customer, field) != value:
            setattr(customer, field, value)
            changed.append(field)
    if changed:
        customer.save(update_fields=changed)
    if changed or "identity_verified" not in conv.context:
        conv.context = {**conv.context, "identity_verified": False}
        conv.save(update_fields=["context", "updated_at"])
        log_event(conv, "customer.identified", fields=changed, verified=False)
        publish_conversation(conv)
    return customer


@transaction.atomic
def post_customer_message(
    conversation_id,
    *,
    body: str,
    value: str | None = None,
    client_msg_id: str | None = None,
    media: dict | None = None,
) -> Message:
    """`media` es aditivo (U2, BR-IN-09): mensaje no textual de un canal externo, sin descarga."""
    from apps.knowledge import engine

    body = (body or "").strip()
    if not body:
        raise ServiceError("empty", "El mensaje está vacío")
    if len(body) > 4000:
        raise ServiceError("too_long", "El mensaje es demasiado largo")

    conv = get_conversation(conversation_id, lock=True)
    payload: dict = {"value": value} if value else {}
    if media:
        payload["media"] = media
    msg, created = _store_message(
        conv, sender_type=Message.Sender.CUSTOMER, body=body, payload=payload, client_msg_id=client_msg_id
    )
    if not created:
        return msg  # reintento: no volver a procesar

    if media and conv.status == Conversation.Status.BOT:
        engine.reprompt_text_only(conv)
    elif conv.status in (Conversation.Status.BOT, Conversation.Status.RESOLVED, Conversation.Status.CLOSED):
        engine.handle(conv, body, value)
    elif conv.status == Conversation.Status.QUEUED:
        realtime.publish(realtime.AGENTS_GROUP, "queue.changed", conversation_dict(conv))
    return msg


# ---------------------------------------------------------------- escalamiento
def escalate(conv: Conversation, *, reason: str, level: int | None = None, priority: int | None = None):
    """'Escala a tercer nivel': pasa la conversación a la cola humana."""
    level = level or settings.SUPPORT["ESCALATION_LEVEL"]
    conv.status = Conversation.Status.QUEUED
    conv.bot_state = "human"
    conv.required_level = level
    conv.escalation_reason = reason[:255]
    conv.queued_at = timezone.now()
    conv.assigned_agent = None
    if priority:
        conv.priority = priority
    conv.save(
        update_fields=[
            "status",
            "bot_state",
            "required_level",
            "escalation_reason",
            "queued_at",
            "assigned_agent",
            "priority",
            "updated_at",
        ]
    )
    log_event(conv, "conversation.escalated", reason=reason, level=level)
    post_bot_message(conv, "Te voy a comunicar con un asesor de soporte. En un momento te atenderá 🙌")
    publish_conversation(conv)
    _after_commit_assign()


def _after_commit_assign():
    if not settings.SUPPORT["AUTO_ASSIGN"]:
        return
    from .dispatch import safe_delay
    from .tasks import assign_queued_conversations

    # Si el broker está caído, el barrido periódico (beat) asignará después.
    transaction.on_commit(lambda: safe_delay(assign_queued_conversations))


# ---------------------------------------------------------------- agentes
def _check_can_act(agent: Agent, conv: Conversation):
    if agent.is_supervisor:
        return
    if conv.status == Conversation.Status.ASSIGNED and conv.assigned_agent_id != agent.id:
        raise ServiceError("forbidden", "La conversación está asignada a otro agente")


def assign(conv: Conversation, agent: Agent, *, by: Agent | None = None, auto: bool = False):
    """Asigna (la conversación debe venir bloqueada con select_for_update)."""
    now = timezone.now()
    previous = conv.assigned_agent
    conv.status = Conversation.Status.ASSIGNED
    conv.assigned_agent = agent
    conv.assigned_at = now
    conv.bot_state = "human"
    conv.save(update_fields=["status", "assigned_agent", "assigned_at", "bot_state", "updated_at"])
    Agent.objects.filter(pk=agent.pk).update(last_assigned_at=now)
    log_event(
        conv,
        "conversation.assigned",
        agent_id=agent.id,
        agent=agent.display_name,
        auto=auto,
        by=by.display_name if by else None,
        previous=previous.display_name if previous else None,
    )
    post_system_message(conv, f"{agent.display_name} se unió a la conversación")
    # El consumer del agente se suscribe a los grupos de la conversación al
    # recibir este evento por su grupo personal.
    realtime.publish(realtime.agent_group(agent.id), "conversation.assigned", conversation_dict(conv), join=conv.id)
    publish_conversation(conv)


@transaction.atomic
def accept(conversation_id, agent: Agent) -> Conversation:
    conv = get_conversation(conversation_id, lock=True)
    if conv.status == Conversation.Status.ASSIGNED and conv.assigned_agent_id == agent.id:
        return conv
    if conv.status not in (Conversation.Status.QUEUED, Conversation.Status.BOT) and not agent.is_supervisor:
        raise ServiceError("invalid_state", "La conversación ya no está en cola")
    _check_can_act(agent, conv)
    assign(conv, agent, by=agent)
    return conv


@transaction.atomic
def post_agent_message(
    conversation_id, agent: Agent, *, body: str, internal: bool = False, client_msg_id: str | None = None
) -> Message:
    body = (body or "").strip()
    if not body:
        raise ServiceError("empty", "El mensaje está vacío")
    conv = get_conversation(conversation_id, lock=True)
    _check_can_act(agent, conv)
    if not internal and conv.status in (Conversation.Status.QUEUED, Conversation.Status.BOT):
        # Responder desde la cola equivale a tomar el caso.
        assign(conv, agent, by=agent)
    msg, _ = _store_message(
        conv,
        sender_type=Message.Sender.AGENT,
        agent=agent,
        body=body,
        visibility=Message.Visibility.INTERNAL if internal else Message.Visibility.PUBLIC,
        client_msg_id=client_msg_id,
    )
    return msg


@transaction.atomic
def resolve(conversation_id, agent: Agent) -> Conversation:
    from apps.integrations import services as integrations
    from apps.knowledge import engine

    conv = get_conversation(conversation_id, lock=True)
    _check_can_act(agent, conv)
    if not conv.is_open:
        return conv
    conv.status = Conversation.Status.RESOLVED
    conv.resolved_at = timezone.now()
    conv.save(update_fields=["status", "resolved_at", "updated_at"])
    log_event(conv, "conversation.resolved", by=agent.display_name)
    engine.ask_csat(conv)
    publish_conversation(conv)
    _after_commit_assign()  # liberó capacidad
    transaction.on_commit(lambda: integrations.external_triage.closed(conv.id))
    return conv


@transaction.atomic
def close(conversation_id, agent: Agent) -> Conversation:
    """Cierra la conversación sin solicitar CSAT (duplicado, spam, prueba, etc.)."""
    from apps.integrations import services as integrations

    conv = get_conversation(conversation_id, lock=True)
    _check_can_act(agent, conv)
    if not conv.is_open:
        return conv
    conv.status = Conversation.Status.CLOSED
    conv.save(update_fields=["status", "updated_at"])
    log_event(conv, "conversation.closed", by=agent.display_name)
    post_system_message(conv, "Conversación cerrada")
    publish_conversation(conv)
    _after_commit_assign()
    transaction.on_commit(lambda: integrations.external_triage.closed(conv.id))
    return conv


@transaction.atomic
def transfer(
    conversation_id, agent: Agent, *, to_agent_id: int | None = None, to_level: int | None = None, note: str = ""
) -> Conversation:
    conv = get_conversation(conversation_id, lock=True)
    _check_can_act(agent, conv)
    if to_agent_id:
        target = Agent.objects.select_related("user").filter(pk=to_agent_id).first()
        if not target:
            raise ServiceError("not_found", "Agente destino no existe")
        if note:
            _store_message(
                conv, sender_type=Message.Sender.AGENT, agent=agent, body=note, visibility=Message.Visibility.INTERNAL
            )
        realtime.publish(realtime.agent_group(agent.id), "conversation.unassigned", {"id": conv.id}, leave=conv.id)
        assign(conv, target, by=agent)
        _after_commit_assign()
        return conv
    level = to_level or conv.required_level
    if note:
        _store_message(
            conv, sender_type=Message.Sender.AGENT, agent=agent, body=note, visibility=Message.Visibility.INTERNAL
        )
    previous_agent_id = conv.assigned_agent_id
    escalate(conv, reason=f"Transferido por {agent.display_name}", level=level)
    if previous_agent_id:
        realtime.publish(
            realtime.agent_group(previous_agent_id), "conversation.unassigned", {"id": conv.id}, leave=conv.id
        )
    return conv


@transaction.atomic
def set_agent_status(agent: Agent, status: str) -> Agent:
    if status not in Agent.Status.values:
        raise ServiceError("invalid_status", "Estado inválido")
    Agent.objects.filter(pk=agent.pk).update(status=status, last_seen_at=timezone.now())
    agent.status = status
    realtime.publish(
        realtime.AGENTS_GROUP, "agent.status", {"agent_id": agent.id, "name": agent.display_name, "status": status}
    )
    if status == Agent.Status.ONLINE:
        _after_commit_assign()
    return agent

# --- fachada triage (AGATE-15) ---
from apps.conversations.triage import process as triage_process  # noqa: F401,E402
