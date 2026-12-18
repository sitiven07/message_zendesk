"""
Motor de triaje de Nivel 1 — Ihungo Channel.

Flujo (según diagrama de base de conocimiento):
  1. Detecta la intención del mensaje entrante.
  2. Nivel 1 (bot resuelve sin agente humano):
       - Consulta de pedido / estado
       - Cancelación de pedido
       - Cambio de franja horaria
       - Preguntas de cobertura, compatibilidad, términos, pagos (IA + KB)
  3. Si la persona indica insatisfacción o pide hablar con un humano → escalate().
  4. Si el intent no se reconoce en N1 → escalate() ("fuera de rango de N1").

Reglas de seguridad:
  - Nunca llama directamente a Wuala antes de que el usuario confirme la acción.
  - Las escrituras (cancelar, cambiar franja) requieren confirmación explícita (sí/no).
  - Solo se cancela/reagenda si el pedido existe y aún está en estado cancelable.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from enum import StrEnum

log = logging.getLogger(__name__)


class Intent(StrEnum):
    ORDER_STATUS = "order_status"          # "¿cómo va mi pedido?" / "estado pedido 123"
    CANCEL_ORDER = "cancel_order"          # "quiero cancelar mi pedido"
    CHANGE_SLOT = "change_slot"            # "quiero cambiar la franja / fecha"
    COVERAGE = "coverage"                  # "¿tienen cobertura en...?"
    COMPATIBILITY = "compatibility"        # "mi celular no es compatible"
    TERMS = "terms"                        # términos y condiciones
    PAYMENTS = "payments"                  # información de pagos
    ESCALATE = "escalate"                  # "quiero hablar con un agente" / "no me ayudó"
    CONFIRM_YES = "confirm_yes"            # confirmación positiva
    CONFIRM_NO = "confirm_no"              # rechazo / no confirmación
    UNKNOWN = "unknown"


# Patrones ordenados por prioridad (primero los más específicos)
_PATTERNS: list[tuple[Intent, list[str]]] = [
    (Intent.ESCALATE, [
        r"\b(agente|humano|persona|asesor|supervisor|habla[r]? con)\b",
        r"\b(no (me )?ayud[oó]|no (me )?sirvi[oó]|no (me )?resuelv[ea]|insatisfech[ao])\b",
        r"\b(quiero hablar|necesito hablar|comunícame|escala[r]?)\b",
    ]),
    (Intent.CONFIRM_YES, [r"^\s*(s[íi]|si|sí|correcto|exacto|ok|okay|dale|adelante|confirmo|acepto)\s*$"]),
    (Intent.CONFIRM_NO, [r"^\s*(no|nop|nel|cancela|cancelar|no (quiero|deseo|acepto))\s*$"]),
    (Intent.CANCEL_ORDER, [
        r"\b(cancel[ae][r]?|anula[r]?|cancelaci[oó]n)\b.*\b(pedido|orden|servicio)\b",
        r"\b(pedido|orden|servicio)\b.*\b(cancel[ae][r]?|anula[r]?)\b",
    ]),
    (Intent.CHANGE_SLOT, [
        r"\b(cambia[r]?|modifica[r]?|reagenda[r]?|reprograma[r]?)\b.*(franja|fecha|hora|horario|d[íi]a)\b",
        r"\b(franja|fecha|hora|horario)\b.*(cambia[r]?|modifica[r]?|otra|diferente)\b",
    ]),
    (Intent.ORDER_STATUS, [
        r"\b(estado|c[oó]mo va|d[oó]nde est[aá]|seguimiento|track|info)\b.*(pedido|orden|entrega)\b",
        r"\b(pedido|orden)\s+#?\d+",
        r"\b(pedido|orden|entrega)\b.*(estado|c[oó]mo|cu[aá]ndo|llegada)\b",
    ]),
    (Intent.COVERAGE, [r"\b(cobertura|zona|cubre|llega[n]?|disponible|zona de servicio)\b"]),
    (Intent.COMPATIBILITY, [r"\b(celular|tel[eé]fono|dispositivo|equipo|compatible|compatibilidad|modelo)\b"]),
    (Intent.PAYMENTS, [r"\b(pago|precio|costo|tarifa|factura|cobro|valor|cuota)\b"]),
    (Intent.TERMS, [r"\b(t[eé]rminos|condiciones|pol[íi]tica|reglamento|contrato)\b"]),
]

_ORDER_ID_RE = re.compile(r"\b(\d{5,10})\b")

UNSATISFIED_TRIGGERS = [
    r"\b(no (me )?ayud[oó]|no funcion[oó]|sigue igual|no resuelv[ea]|mal servicio)\b",
    r"\b(insatisfech[ao]|molest[ao]|frustrad[ao]|decepcionad[ao])\b",
    r"\bno (est[aó][y]? conforme|qued[eé] conforme)\b",
]


# ---- estado de sesión de triaje ------------------------------------------------

class TriageStep(StrEnum):
    START = "start"
    AWAITING_ORDER_ID = "awaiting_order_id"
    CONFIRMING_CANCEL = "confirming_cancel"
    AWAITING_SLOT_DATE = "awaiting_slot_date"
    CONFIRMING_SLOT = "confirming_slot"
    AWAITING_CANCEL_REASON = "awaiting_cancel_reason"
    DONE = "done"


@dataclass
class TriageContext:
    """Estado persistente de una conversación en el triaje (se guarda en conv.context)."""

    step: str = TriageStep.START
    order_id: str = ""
    new_date: str = ""
    new_slot: str = ""
    cancel_reason_id: int = 0
    pending_intent: str = ""
    attempts: int = 0
    extra: dict = field(default_factory=dict)

    @classmethod
    def from_conv_context(cls, ctx: dict) -> TriageContext:
        t = ctx.get("triage", {})
        return cls(
            step=t.get("step", TriageStep.START),
            order_id=t.get("order_id", ""),
            new_date=t.get("new_date", ""),
            new_slot=t.get("new_slot", ""),
            cancel_reason_id=int(t.get("cancel_reason_id", 0)),
            pending_intent=t.get("pending_intent", ""),
            attempts=int(t.get("attempts", 0)),
            extra=t.get("extra", {}),
        )

    def to_dict(self) -> dict:
        return {
            "step": self.step,
            "order_id": self.order_id,
            "new_date": self.new_date,
            "new_slot": self.new_slot,
            "cancel_reason_id": self.cancel_reason_id,
            "pending_intent": self.pending_intent,
            "attempts": self.attempts,
            "extra": self.extra,
        }


# ---- detección de intención ---------------------------------------------------

def detect_intent(text: str) -> Intent:
    low = text.lower()
    for intent, pats in _PATTERNS:
        for pat in pats:
            if re.search(pat, low):
                return intent
    return Intent.UNKNOWN


def is_unsatisfied(text: str) -> bool:
    low = text.lower()
    return any(re.search(p, low) for p in UNSATISFIED_TRIGGERS)


def extract_order_id(text: str) -> str:
    m = _ORDER_ID_RE.search(text)
    return m.group(1) if m else ""


def extract_date(text: str) -> str:
    """Extrae una fecha en formato DD/MM/YYYY o YYYY-MM-DD."""
    m = re.search(r"\b(\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4})\b", text)
    return m.group(1) if m else ""


# ---- respuestas del bot -------------------------------------------------------

ESCALATION_MSG = (
    "Entiendo, te voy a conectar con uno de nuestros agentes para que te ayude "
    "de manera personalizada. Un momento por favor."
)

UNSATISFIED_MSG = (
    "Lamento que no haya podido resolver tu consulta. Te transfiero con un agente "
    "de soporte humano para darte una atención más completa."
)

UNKNOWN_MSG = (
    "No estoy seguro de cómo ayudarte con eso. ¿Quieres que te comunique con un "
    "agente de soporte o puedo intentar responder otra pregunta?"
)

CONFIRM_CANCEL_TPLT = (
    "Para cancelar el pedido #{order_id}, necesito confirmar que deseas proceder. "
    "Por favor responde *Sí* para confirmar o *No* para cancelar la solicitud."
)

CONFIRM_SLOT_TPLT = (
    "Para cambiar la fecha de tu pedido #{order_id} a *{new_date}*, "
    "confirma respondiendo *Sí* o *No*."
)

ASK_ORDER_ID = "¿Cuál es el número de tu pedido? (es un número de 5 a 10 dígitos)"

ASK_NEW_DATE = "¿A qué fecha quieres cambiar la entrega? (formato DD/MM/YYYY o YYYY-MM-DD)"


def build_order_summary(data: dict) -> str:
    """Construye un resumen legible del pedido para el cliente."""
    oid = data.get("id") or data.get("order_id", "—")
    status = data.get("status") or data.get("state", "—")
    date = data.get("scheduled_date") or data.get("delivery_date", "—")
    address = data.get("address") or data.get("delivery_address", "—")
    return (
        f"📦 *Pedido #{oid}*\n"
        f"Estado: {status}\n"
        f"Fecha programada: {date}\n"
        f"Dirección: {address}"
    )


# ---- motor principal ----------------------------------------------------------

@dataclass
class TriageResult:
    reply: str
    should_escalate: bool = False
    escalation_reason: str = ""
    updated_context: dict | None = None  # None = sin cambio


def process(
    text: str,
    conv_context: dict,
    *,
    conversation_id: int | None = None,
) -> TriageResult:
    """
    Punto de entrada del triaje. Recibe el texto del cliente y el contexto
    actual de la conversación; devuelve la respuesta y si hay que escalar.
    """
    from apps.integrations.resilience import IntegrationError, NotFound
    from apps.integrations.services import wuala_client as wuala

    triage = TriageContext.from_conv_context(conv_context)
    triage.attempts += 1

    # Si hay demasiados intentos sin resolución → escalar
    if triage.attempts > 6:
        return TriageResult(
            reply=UNSATISFIED_MSG,
            should_escalate=True,
            escalation_reason="Demasiados intentos sin resolución (N1)",
        )

    # Detectar si el cliente pide hablar con humano o está insatisfecho
    intent = detect_intent(text)
    if intent == Intent.ESCALATE or is_unsatisfied(text):
        return TriageResult(
            reply=ESCALATION_MSG,
            should_escalate=True,
            escalation_reason="Cliente solicitó agente humano",
        )

    step = triage.step

    # ---- flujo de cancelación ------------------------------------------------
    if step == TriageStep.CONFIRMING_CANCEL:
        if intent == Intent.CONFIRM_YES:
            from apps.contracts import services as contracts
            try:
                reasons = wuala.get_cancellation_reasons()
                reason_id = reasons[0]["id"] if reasons else 2
            except Exception:
                reason_id = 2
            ikey = f"bot:cancel:{triage.order_id}:{conversation_id}"
            ok, msg = contracts.bot_execute(
                "order.bot_cancel",
                {"order_id": triage.order_id, "reason_id": reason_id,
                 "description": "Cancelación confirmada por cliente vía chat"},
                conversation_id=conversation_id,
                idempotency_key=ikey,
            )
            triage.step = TriageStep.DONE
            return TriageResult(reply=msg, updated_context={"triage": triage.to_dict()})
        elif intent == Intent.CONFIRM_NO:
            triage.step = TriageStep.DONE
            return TriageResult(
                reply="Entendido, no se realizó ningún cambio. ¿Puedo ayudarte con algo más?",
                updated_context={"triage": triage.to_dict()},
            )
        # respuesta ambigua
        return TriageResult(
            reply=(
                f"Por favor responde *Sí* para confirmar la cancelación"
                f" del pedido #{triage.order_id}, o *No* para cancelarla."
            ),
            updated_context={"triage": triage.to_dict()},
        )

    # ---- flujo de cambio de franja -------------------------------------------
    if step == TriageStep.AWAITING_SLOT_DATE:
        new_date = extract_date(text)
        if not new_date:
            return TriageResult(
                reply="No reconocí la fecha. Por favor envíala en formato *DD/MM/YYYY* o *YYYY-MM-DD*.",
                updated_context={"triage": triage.to_dict()},
            )
        triage.new_date = new_date
        triage.step = TriageStep.CONFIRMING_SLOT
        return TriageResult(
            reply=CONFIRM_SLOT_TPLT.format(order_id=triage.order_id, new_date=new_date),
            updated_context={"triage": triage.to_dict()},
        )

    if step == TriageStep.CONFIRMING_SLOT:
        if intent == Intent.CONFIRM_YES:
            from apps.contracts import services as contracts
            ikey = f"bot:slot:{triage.order_id}:{triage.new_date}:{conversation_id}"
            ok, msg = contracts.bot_execute(
                "order.bot_change_date",
                {"order_id": triage.order_id, "new_date": triage.new_date, "delivery_window": 7},
                conversation_id=conversation_id,
                idempotency_key=ikey,
            )
            triage.step = TriageStep.DONE
            return TriageResult(reply=msg, updated_context={"triage": triage.to_dict()})
        elif intent == Intent.CONFIRM_NO:
            triage.step = TriageStep.DONE
            return TriageResult(
                reply="Entendido, no se realizó ningún cambio de fecha. ¿Puedo ayudarte con algo más?",
                updated_context={"triage": triage.to_dict()},
            )
        return TriageResult(
            reply=f"Responde *Sí* para confirmar el cambio al {triage.new_date} o *No* para cancelar.",
            updated_context={"triage": triage.to_dict()},
        )

    # ---- flujo de solicitar order_id -----------------------------------------
    if step == TriageStep.AWAITING_ORDER_ID:
        order_id = extract_order_id(text)
        if not order_id:
            return TriageResult(
                reply=ASK_ORDER_ID,
                updated_context={"triage": triage.to_dict()},
            )
        triage.order_id = order_id
        pending = triage.pending_intent

        if pending == Intent.CANCEL_ORDER:
            triage.step = TriageStep.CONFIRMING_CANCEL
            return TriageResult(
                reply=CONFIRM_CANCEL_TPLT.format(order_id=order_id),
                updated_context={"triage": triage.to_dict()},
            )
        if pending == Intent.CHANGE_SLOT:
            triage.step = TriageStep.AWAITING_SLOT_DATE
            return TriageResult(
                reply=ASK_NEW_DATE,
                updated_context={"triage": triage.to_dict()},
            )
        # ORDER_STATUS
        try:
            data = wuala.get_order(order_id)
            triage.step = TriageStep.DONE
            return TriageResult(
                reply=build_order_summary(data),
                updated_context={"triage": triage.to_dict()},
            )
        except NotFound:
            triage.step = TriageStep.DONE
            return TriageResult(
                reply=f"No encontré ningún pedido con el número *{order_id}*. Verifica el número e intenta de nuevo.",
                updated_context={"triage": triage.to_dict()},
            )
        except IntegrationError as exc:
            log.warning("triage get_order %s: %s", order_id, exc)
            return TriageResult(
                reply="Tuve un problema al consultar el pedido. Inténtalo en unos minutos o te conecto con un agente.",
                updated_context={"triage": triage.to_dict()},
            )

    # ---- estado START o intención nueva --------------------------------------
    if intent == Intent.ORDER_STATUS:
        order_id = extract_order_id(text)
        if order_id:
            try:
                data = wuala.get_order(order_id)
                triage.step = TriageStep.DONE
                return TriageResult(
                    reply=build_order_summary(data),
                    updated_context={"triage": triage.to_dict()},
                )
            except NotFound:
                return TriageResult(
                    reply=f"No encontré el pedido *{order_id}*. ¿Puedes verificar el número?",
                    updated_context={"triage": triage.to_dict()},
                )
            except IntegrationError as exc:
                log.warning("triage get_order %s: %s", order_id, exc)
        triage.step = TriageStep.AWAITING_ORDER_ID
        triage.pending_intent = Intent.ORDER_STATUS
        return TriageResult(reply=ASK_ORDER_ID, updated_context={"triage": triage.to_dict()})

    if intent == Intent.CANCEL_ORDER:
        order_id = extract_order_id(text)
        triage.order_id = order_id
        if order_id:
            triage.step = TriageStep.CONFIRMING_CANCEL
            return TriageResult(
                reply=CONFIRM_CANCEL_TPLT.format(order_id=order_id),
                updated_context={"triage": triage.to_dict()},
            )
        triage.step = TriageStep.AWAITING_ORDER_ID
        triage.pending_intent = Intent.CANCEL_ORDER
        return TriageResult(reply=ASK_ORDER_ID, updated_context={"triage": triage.to_dict()})

    if intent == Intent.CHANGE_SLOT:
        order_id = extract_order_id(text)
        triage.order_id = order_id
        if order_id:
            triage.step = TriageStep.AWAITING_SLOT_DATE
            return TriageResult(reply=ASK_NEW_DATE, updated_context={"triage": triage.to_dict()})
        triage.step = TriageStep.AWAITING_ORDER_ID
        triage.pending_intent = Intent.CHANGE_SLOT
        return TriageResult(reply=ASK_ORDER_ID, updated_context={"triage": triage.to_dict()})

    # Intents informativos: se delegan a la IA / KB
    if intent in (Intent.COVERAGE, Intent.COMPATIBILITY, Intent.TERMS, Intent.PAYMENTS):
        return _ai_reply(text, intent)

    # UNKNOWN — ofrecer escalar
    return TriageResult(
        reply=UNKNOWN_MSG,
        updated_context={"triage": triage.to_dict()},
    )


def _ai_reply(text: str, intent: Intent) -> TriageResult:
    """Consulta la IA (Anthropic / KB) para respuestas informativas de N1."""
    import httpx as _httpx
    from django.conf import settings

    cfg = settings.AI
    if cfg["PROVIDER"] == "anthropic" and cfg["API_KEY"]:
        system = (
            "Eres el asistente de soporte de Wuala / Ihungo Channel. "
            "Responde en español, en tono cercano y profesional, en máximo 80 palabras. "
            "Ayuda con preguntas de soporte, precios, pedidos, problemas técnicos y dudas generales. "
            "Si necesitas información específica de un pedido, pide el número de pedido."
        )
        try:
            resp = _httpx.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": cfg["API_KEY"],
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": cfg["MODEL"],
                    "max_tokens": 300,
                    "system": system,
                    "messages": [{"role": "user", "content": text}],
                },
                timeout=_httpx.Timeout(cfg.get("TIMEOUT", 20)),
            )
            if resp.status_code == 200:
                reply = "".join(b.get("text", "") for b in resp.json().get("content", [])).strip()
                if reply:
                    return TriageResult(reply=reply)
        except Exception:
            log.exception("triage _ai_reply: fallo Anthropic")

    # Fallback genérico
    _fallbacks = {
        Intent.COVERAGE: (
            "Nuestro servicio está disponible en las principales ciudades del país."
            " Para verificar cobertura en tu zona específica, escribe tu ciudad o dirección."
        ),
        Intent.COMPATIBILITY: (
            "La mayoría de smartphones Android e iOS son compatibles."
            " Si tienes dudas con tu modelo específico, indícame la marca y modelo."
        ),
        Intent.TERMS: (
            "Puedes consultar nuestros términos y condiciones en nuestra página web oficial."
            " ¿Tienes alguna duda específica sobre ellos?"
        ),
        Intent.PAYMENTS: (
            "Aceptamos pagos en efectivo contra entrega, tarjetas débito/crédito"
            " y transferencias bancarias. ¿Tienes alguna pregunta específica sobre pagos?"
        ),
    }
    return TriageResult(reply=_fallbacks.get(intent, UNKNOWN_MSG))
