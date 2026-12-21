"""
Motor del flujo conversacional — implementación del diagrama
"Base de conocimiento nivel 1".

    Atención al usuario → Chat principal → Bienvenida → Opción a elegir
      → Menú principal (Técnica | Operativa | Legal | Financiera | Información)
      → Selección → Apertura de caso → Opción N → Tema
         ├─ Tema KB: IA + Base de conocimiento → Respuesta de cara al cliente
         └─ Tema operativo: consulta API Wuala (OpenAPI) → valida reglas →
            corrección automática o propuesta para aprobación (tarea Celery)
      → IF primera vez → "¿Se solucionó tu caso?"
             SÍ → resuelto (+ encuesta CSAT)
             NO → vuelve a la Opción N
        IF segunda vez → Escala a tercer nivel (agente humano)

Estados (`Conversation.bot_state`):
    start, main_menu, topic_menu, collect_order, collect_slot,
    awaiting_ai, awaiting_operation, ask_resolved, csat, done, human

El motor es síncrono y rápido: nunca llama APIs externas. Todo lo lento (IA,
integraciones) se delega a Celery y vuelve por `deliver_answer()`.
"""

from __future__ import annotations

import re
import unicodedata

from django.conf import settings
from django.db import transaction

from apps.conversations import services
from apps.conversations.models import Conversation

from .models import Category, Topic

YES = {"si", "s", "sí", "yes", "claro", "listo", "ya", "solucionado", "resuelto"}
NO = {"no", "n", "nop", "nada", "aun no", "todavia no", "no funciono", "no se soluciono"}
ESCALATE_WORDS = {"agente", "asesor", "humano", "persona", "hablar con un asesor", "hablar con agente"}
MENU_WORDS = {"menu", "menú", "inicio", "volver", "0"}
ORDER_RE = re.compile(r"^[A-Za-z0-9\-]{4,30}$")

SLOTS = [
    {"label": "Mañana (8:00 – 12:00)", "value": "slot:morning"},
    {"label": "Tarde (12:00 – 16:00)", "value": "slot:afternoon"},
    {"label": "Noche (16:00 – 20:00)", "value": "slot:evening"},
]
YES_NO = [{"label": "Sí, se solucionó", "value": "yes"}, {"label": "No", "value": "no"}]
CSAT = [{"label": "⭐" * n, "value": f"csat:{n}"} for n in range(5, 0, -1)]
BACK = {"label": "↩ Menú principal", "value": "nav:menu"}
HUMAN = {"label": "Hablar con un asesor", "value": "nav:human"}


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", (text or "").strip().lower())
    return "".join(c for c in text if not unicodedata.combining(c)).strip(" .!¡?¿")


# ----------------------------------------------------------------- utilidades
def _save(conv: Conversation, *fields):
    conv.save(update_fields=[*fields, "updated_at"])


def _set_state(conv: Conversation, state: str, *extra_fields):
    conv.bot_state = state
    _save(conv, "bot_state", *extra_fields)


def _main_menu_options():
    return [
        {"label": f"{c.option_number}. {c.name}", "value": f"cat:{c.code}"}
        for c in Category.objects.filter(is_active=True)
    ]


def _topic_options(category: Category):
    topics = category.topics.filter(is_active=True)
    return [{"label": f"{i}. {t.name}", "value": f"topic:{t.code}"} for i, t in enumerate(topics, 1)] + [BACK]


def _match_option(text: str, value: str | None, options: list[dict]) -> str | None:
    """Acepta el valor del botón, el número de la opción o el nombre escrito."""
    if value and any(o["value"] == value for o in options):
        return value
    t = normalize(text)
    for i, o in enumerate(options, 1):
        label = normalize(re.sub(r"^\d+\.\s*", "", o["label"]))
        if t == str(i) or t == label or (len(t) >= 4 and t in label):
            return o["value"]
    return None


def _next_seq(conv: Conversation) -> int:
    """Secuencia para descartar respuestas de tareas que quedaron obsoletas."""
    conv.context["seq"] = int(conv.context.get("seq", 0)) + 1
    return conv.context["seq"]


# ----------------------------------------------------------------- entradas
def start(conv: Conversation):
    name = conv.customer.name.split(" ")[0]
    services.post_bot_message(
        conv,
        f"¡Hola {name}! 👋 Bienvenido(a) al soporte de Wuala. Estoy aquí para ayudarte.",
    )
    show_main_menu(conv)


def show_main_menu(conv: Conversation):
    conv.category = None
    conv.topic = None
    services.post_bot_message(conv, "¿Sobre qué tema necesitas ayuda? Elige una opción:", options=_main_menu_options())
    _set_state(conv, "main_menu", "category", "topic")


def show_topics(conv: Conversation, category: Category, intro: str | None = None):
    conv.category = category
    conv.topic = None
    services.post_bot_message(
        conv,
        intro or f"Opción {category.option_number} — {category.name}. ¿Cuál es tu caso?",
        options=_topic_options(category),
    )
    _set_state(conv, "topic_menu", "category", "topic")


def handle(conv: Conversation, text: str, value: str | None = None):
    """Procesa un mensaje del cliente mientras lo atiende el bot."""
    t = normalize(text)

    # Conversación cerrada/resuelta: un nuevo mensaje abre un caso nuevo
    # (excepto si está respondiendo la encuesta).
    if conv.status in (Conversation.Status.RESOLVED, Conversation.Status.CLOSED) and conv.bot_state != "csat":
        _reopen(conv)
        return

    if value == "nav:human" or t in ESCALATE_WORDS:
        services.escalate(conv, reason="El cliente pidió un asesor")
        return
    if value == "nav:menu" or t in MENU_WORDS:
        show_main_menu(conv)
        return

    handler = STATE_HANDLERS.get(conv.bot_state, _on_unknown)
    handler(conv, text, value)


def _reopen(conv: Conversation):
    conv.status = Conversation.Status.BOT
    conv.attempts = 0
    conv.context = {}
    conv.resolved_at = None
    _save(conv, "status", "attempts", "context", "resolved_at")
    services.log_event(conv, "conversation.reopened")
    services.post_bot_message(conv, "¡Hola de nuevo! Abrimos un caso nuevo para ti.")
    show_main_menu(conv)
    services.publish_conversation(conv)


def _on_main_menu(conv, text, value):
    options = _main_menu_options()
    chosen = _match_option(text, value, options)
    if not chosen:
        services.post_bot_message(conv, "No reconocí esa opción 🤔. Elige una del menú:", options=options)
        return
    category = Category.objects.get(code=chosen.split(":", 1)[1])
    services.log_event(conv, "flow.category_selected", category=category.name)
    show_topics(conv, category)


def _on_topic_menu(conv, text, value):
    options = _topic_options(conv.category)
    chosen = _match_option(text, value, options)
    if not chosen or chosen == BACK["value"]:
        if chosen == BACK["value"]:
            show_main_menu(conv)
        else:
            services.post_bot_message(conv, "Elige una de las opciones de la lista:", options=options)
        return
    topic = Topic.objects.select_related("category").get(code=chosen.split(":", 1)[1])
    conv.topic = topic
    services.log_event(conv, "flow.topic_selected", topic=topic.name, handler=topic.handler)
    if topic.requires_order_id:
        _save(conv, "topic")
        services.post_bot_message(conv, "Por favor escribe el número de tu pedido (ej. WU-12345):")
        _set_state(conv, "collect_order")
    else:
        _dispatch_ai(conv)


def _on_collect_order(conv, text, value):
    order_id = (text or "").strip().upper()
    if not ORDER_RE.match(order_id):
        services.post_bot_message(
            conv, "Ese número no parece válido. Escribe solo el número del pedido (letras, números o guiones)."
        )
        return
    conv.context["order_id"] = order_id
    if conv.topic.requires_slot:
        _save(conv, "context")
        services.post_bot_message(conv, "¿A qué franja horaria quieres moverlo?", options=SLOTS)
        _set_state(conv, "collect_slot")
        return
    _dispatch_operation(conv)


def _on_collect_slot(conv, text, value):
    chosen = _match_option(text, value, SLOTS)
    if not chosen:
        services.post_bot_message(conv, "Elige una franja de la lista:", options=SLOTS)
        return
    conv.context["slot"] = chosen.split(":", 1)[1]
    _dispatch_operation(conv)


def _on_waiting(conv, text, value):
    services.post_bot_message(conv, "Sigo revisando tu caso, dame un momento ⏳")


def _on_ask_resolved(conv, text, value):
    t = normalize(text)
    if value == "yes" or t in YES:
        mark_resolved_by_bot(conv)
        return
    if value == "no" or t in NO:
        conv.attempts += 1
        _save(conv, "attempts")
        services.log_event(conv, "flow.not_solved", attempt=conv.attempts)
        if conv.attempts >= settings.SUPPORT["MAX_BOT_ATTEMPTS"]:
            # "IF segunda vez → Escala a tercer nivel"
            services.escalate(conv, reason=f"Sin solución tras {conv.attempts} intentos con el bot")
            return
        # "NO → vuelve a la Opción N"
        show_topics(
            conv,
            conv.category,
            intro="Lamento que no se haya solucionado 😕. Revisemos de nuevo: ¿cuál opción describe mejor tu caso?",
        )
        return
    services.post_bot_message(conv, "¿Se solucionó tu caso?", options=YES_NO)


def _on_csat(conv, text, value):
    score = None
    raw = value.split(":", 1)[1] if value and value.startswith("csat:") else ""
    if raw in {"1", "2", "3", "4", "5"}:
        score = int(raw)
    elif normalize(text) in {"1", "2", "3", "4", "5"}:
        score = int(normalize(text))
    if score is None:
        # No quiso calificar: tratamos el mensaje como un caso nuevo.
        conv.bot_state = "done"
        _reopen(conv)
        return
    conv.csat = score
    conv.status = Conversation.Status.CLOSED
    conv.bot_state = "done"
    _save(conv, "csat", "status", "bot_state")
    services.log_event(conv, "conversation.csat", score=score)
    services.post_bot_message(conv, "¡Gracias por tu calificación! Si necesitas algo más, escríbenos 💚")
    services.publish_conversation(conv)


def _on_unknown(conv, text, value):
    show_main_menu(conv)


TEXT_ONLY_NOTICE = "Por ahora solo puedo leer texto 🙏"


def reprompt_text_only(conv: Conversation):
    """
    U2 (BR-IN-09): el cliente envió foto/audio/ubicación… El bot avisa que solo lee texto y
    repite la última pregunta con opciones (o el menú si no la hay). No cambia el estado.
    """
    if conv.bot_state in ("awaiting_ai", "awaiting_operation"):
        services.post_bot_message(conv, f"{TEXT_ONLY_NOTICE}. Sigo revisando tu caso ⏳")
        return
    last = (
        conv.messages.filter(sender_type="bot", payload__has_key="options")
        .order_by("-id")
        .only("body", "payload")
        .first()
    )
    if last is None:
        services.post_bot_message(conv, f"{TEXT_ONLY_NOTICE}.")
        show_main_menu(conv)
        return
    services.post_bot_message(conv, f"{TEXT_ONLY_NOTICE}. {last.body}", options=last.payload["options"])


def _on_start(conv, text, value):
    """Conversación abierta sin bot (p. ej. canal externo, U2): el primer mensaje recibe el saludo."""
    start(conv)


STATE_HANDLERS = {
    "start": _on_start,
    "main_menu": _on_main_menu,
    "topic_menu": _on_topic_menu,
    "collect_order": _on_collect_order,
    "collect_slot": _on_collect_slot,
    "awaiting_ai": _on_waiting,
    "awaiting_operation": _on_waiting,
    "ask_resolved": _on_ask_resolved,
    "csat": _on_csat,
    "done": _on_unknown,
}


# ----------------------------------------------------------------- tareas
def _enqueue(task, conv_id: int, seq: int, state: str):
    """Encola tras el commit; si el broker está caído, escala a humano (BR-06)."""
    from apps.conversations.dispatch import escalate_stuck, safe_delay

    def on_fail():
        escalate_stuck(conv_id, seq, state, "Servicio de procesamiento no disponible")

    transaction.on_commit(lambda: safe_delay(task, conv_id, seq, on_fail=on_fail))


def _dispatch_ai(conv: Conversation):
    from .tasks import generate_ai_answer

    seq = _next_seq(conv)
    conv.bot_state = "awaiting_ai"
    _save(conv, "topic", "context", "bot_state")
    services.bot_typing(conv, True)
    _enqueue(generate_ai_answer, conv.id, seq, "awaiting_ai")


def _dispatch_operation(conv: Conversation):
    from apps.integrations.tasks import run_operation

    seq = _next_seq(conv)
    conv.bot_state = "awaiting_operation"
    _save(conv, "context", "bot_state")
    services.post_bot_message(conv, "Estoy gestionando tu solicitud con nuestros sistemas, un momento… ⚙️")
    services.bot_typing(conv, True)
    _enqueue(run_operation, conv.id, seq, "awaiting_operation")


def is_current(conv: Conversation, seq: int, state: str) -> bool:
    return conv.bot_state == state and int(conv.context.get("seq", 0)) == int(seq)


def deliver_answer(conv: Conversation, text: str, **payload):
    """'Respuesta de cara al cliente' + 'Pregunta de solución a apertura de caso'."""
    services.bot_typing(conv, False)
    services.post_bot_message(conv, text, **payload)
    services.post_bot_message(conv, "¿Se solucionó tu caso?", options=YES_NO + [HUMAN])
    _set_state(conv, "ask_resolved")


def redirect_to_category(conv: Conversation, category_code: str, reason: str):
    """Finalización de pedido → IF → Técnica → Opción 1."""
    services.bot_typing(conv, False)
    category = Category.objects.get(code=category_code)
    services.log_event(conv, "flow.redirected", to=category.name, reason=reason)
    show_topics(conv, category, intro=f"{reason} Te paso a la Opción {category.option_number} — {category.name}:")


def mark_resolved_by_bot(conv: Conversation):
    from django.utils import timezone

    conv.status = Conversation.Status.RESOLVED
    conv.resolved_at = timezone.now()
    _save(conv, "status", "resolved_at")
    services.log_event(conv, "conversation.resolved", by="bot")
    ask_csat(conv)
    services.publish_conversation(conv)


def ask_csat(conv: Conversation):
    services.post_bot_message(conv, "¡Qué bien! ¿Cómo calificarías la atención que recibiste?", options=CSAT)
    _set_state(conv, "csat")
