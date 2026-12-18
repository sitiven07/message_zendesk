"""
Consumers WebSocket (Django Channels, asíncronos).

Protocolo JSON común:
  cliente → servidor: {"type": "...", ...}
  servidor → cliente: {"type": "<evento>", "data": {...}}
  Los comandos con "ref" reciben {"type": "ack", "ref": ..., "ok": bool, ...}

Cliente (widget)   ws/chat/?token=<widget_token>&after=<last_msg_id>
  message.send {body, value?, client_msg_id}   typing {is_typing}
  sync {after}   ping

Agente (panel)     ws/agent/?token=<jwt>
  conversation.subscribe {conversation_id, after?}   conversation.unsubscribe
  message.send {conversation_id, body, internal?, client_msg_id}
  typing {conversation_id, is_typing}
  conversation.accept | conversation.resolve | conversation.close {conversation_id}
  conversation.transfer {conversation_id, to_agent_id? | to_level?, note?}
  correction.approve | correction.reject {correction_id, reason?}
  agent.status {status}   ping
"""

import logging
import re
import time

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.conf import settings

from apps.accounts.models import Agent

from . import presence, realtime, services
from .models import Conversation, Message
from .serializers import conversation_dict, event_dict, message_dict

log = logging.getLogger(__name__)
security = logging.getLogger("security")
CLIENT_MSG_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
MAX_VALUE_LEN = 120


def int_arg(content: dict, key: str, *, required: bool = True, minimum: int = 1, maximum: int | None = None):
    """Entero validado de un comando WS (BR-12). Inválido → ServiceError('invalid')."""
    raw = content.get(key)
    if raw is None or raw == "":
        if required:
            raise services.ServiceError("invalid", f"Falta el campo '{key}'")
        return None
    if isinstance(raw, bool) or not (isinstance(raw, int) or (isinstance(raw, str) and raw.isdigit())):
        raise services.ServiceError("invalid", f"'{key}' debe ser un número entero")
    value = int(raw)
    if value < minimum or (maximum is not None and value > maximum):
        raise services.ServiceError("invalid", f"'{key}' fuera de rango")
    return value


def client_msg_id_arg(content: dict) -> str | None:
    raw = content.get("client_msg_id")
    if raw in (None, ""):
        return None
    if not isinstance(raw, str) or not CLIENT_MSG_ID_RE.match(raw):
        raise services.ServiceError("invalid", "client_msg_id inválido")
    return raw


def value_arg(content: dict) -> str | None:
    raw = content.get("value")
    if raw in (None, ""):
        return None
    if not isinstance(raw, str) or len(raw) > MAX_VALUE_LEN:
        raise services.ServiceError("invalid", "value inválido")
    return raw


class BaseConsumer(AsyncJsonWebsocketConsumer):
    RATE = (20, 10.0)  # máx 20 comandos cada 10 s por conexión

    async def connect(self):
        self._bucket = []
        await self.setup()

    async def setup(self):
        raise NotImplementedError

    async def reject(self, reason: str):
        security.warning(
            "websocket rechazado",
            extra={
                "event": "ws_rejected",
                "path": self.scope.get("path"),
                "reason": reason,
                "ip": (self.scope.get("client") or [None])[0],
            },
        )
        await self.close(code=4401)

    async def receive(self, text_data=None, bytes_data=None, **kwargs):
        size = len(text_data or "") + len(bytes_data or b"")
        if size > settings.SUPPORT["WS_MAX_FRAME_BYTES"]:
            await self.send_json({"type": "error", "code": "too_large", "message": "Mensaje demasiado grande"})
            return
        try:
            content = await self.decode_json(text_data)
        except ValueError:
            await self.send_json({"type": "error", "code": "invalid_json", "message": "JSON inválido"})
            return
        await self.receive_json(content, **kwargs)

    def _rate_ok(self) -> bool:
        now = time.monotonic()
        n, window = self.RATE
        self._bucket = [t for t in self._bucket if now - t < window]
        if len(self._bucket) >= n:
            return False
        self._bucket.append(now)
        return True

    async def receive_json(self, content, **kwargs):
        if not isinstance(content, dict):
            await self.send_json({"type": "error", "code": "invalid", "message": "Se esperaba un objeto JSON"})
            return
        kind = content.get("type") if isinstance(content.get("type"), str) else None
        if kind == "ping":
            await self.send_json({"type": "pong", "t": content.get("t")})
            return
        if kind not in {"typing"} and not self._rate_ok():
            await self.send_json(
                {"type": "error", "code": "rate_limited", "message": "Vas muy rápido, espera un momento"}
            )
            return
        handler = getattr(self, "cmd_" + (kind or "").replace(".", "_"), None)
        ref = content.get("ref")
        if handler is None:
            await self.send_json({"type": "error", "code": "unknown_command", "ref": ref})
            return
        try:
            result = await handler(content)
            if ref is not None:
                await self.send_json({"type": "ack", "ref": ref, "ok": True, "data": result})
        except services.ServiceError as exc:
            await self.send_json({"type": "ack", "ref": ref, "ok": False, "code": exc.code, "message": exc.message})
        except Exception:  # noqa: BLE001
            log.exception("Error procesando comando %s", kind)
            await self.send_json(
                {"type": "ack", "ref": ref, "ok": False, "code": "server_error", "message": "Error interno"}
            )

    # Mensajes del channel layer ({"type": "event", ...}) → al socket
    async def event(self, msg):
        if msg.get("sender") and msg["sender"] == self.channel_name:
            return  # no reenviar mi propio "typing"
        await self.send_json({"type": msg["event"], "data": msg["data"]})

    async def join(self, *groups):
        for g in groups:
            await self.channel_layer.group_add(g, self.channel_name)
            self.groups_joined.add(g)

    async def leave(self, *groups):
        for g in groups:
            await self.channel_layer.group_discard(g, self.channel_name)
            self.groups_joined.discard(g)

    async def disconnect(self, code):
        for g in list(getattr(self, "groups_joined", ())):
            await self.channel_layer.group_discard(g, self.channel_name)


# ======================================================================= cliente
class CustomerConsumer(BaseConsumer):
    async def setup(self):
        self.groups_joined = set()
        self.conversation_id = self.scope.get("widget_conversation_id")
        if not self.conversation_id:
            await self.reject("widget_token_invalido")
            return
        snapshot = await self._snapshot(int(self.scope_after() or 0))
        if snapshot is None:
            await self.close(code=4404)
            return
        await self.join(realtime.conv_public_group(self.conversation_id))
        await self.accept()
        await self.send_json({"type": "hello", "data": snapshot})

    def scope_after(self):
        from urllib.parse import parse_qs

        qs = parse_qs(self.scope.get("query_string", b"").decode())
        val = (qs.get("after") or ["0"])[0]
        return val if val.isdigit() else "0"

    @database_sync_to_async
    def _snapshot(self, after: int):
        conv = Conversation.objects.select_related(*services.CONV_RELATED).filter(pk=self.conversation_id).first()
        if conv is None:
            return None
        msgs = (
            Message.objects.filter(conversation=conv, visibility=Message.Visibility.PUBLIC, id__gt=after)
            .select_related("agent__user")
            .order_by("id")[:500]
        )
        return {"conversation": conversation_dict(conv, staff=False), "messages": [message_dict(m) for m in msgs]}

    async def cmd_message_send(self, c):
        body = str(c.get("body", ""))[:4000]
        msg = await database_sync_to_async(services.post_customer_message)(
            self.conversation_id,
            body=body,
            value=value_arg(c),
            client_msg_id=client_msg_id_arg(c),
        )
        await database_sync_to_async(self._run_triage)(body)
        return {"id": msg.id}

    def _run_triage(self, text: str) -> None:
        """Si la conversación está en modo bot, ejecuta el triaje y publica la respuesta."""
        import httpx
        from apps.integrations import services as integrations

        conv = Conversation.objects.filter(pk=self.conversation_id).first()
        if conv is None or conv.status != Conversation.Status.BOT:
            return

        # --- Triage externo (servicio RAG/IA) si está configurado ---
        if integrations.external_triage.is_enabled():
            try:
                sender = ""
                if conv.customer:
                    sender = getattr(conv.customer, "name", "") or ""
                data = integrations.external_triage.inbound(
                    message=text,
                    conversation_id=conv.id,
                    sender_name=sender,
                )
                reply = data.get("reply") or "Un momento, estamos revisando tu consulta."
                escalated = bool(data.get("escalated", False))
            except httpx.HTTPError as exc:
                log.warning("external_triage.inbound falló: %s — usando triage local", exc)
                escalated = False
                reply = None

            if reply:
                services.post_bot_message(conv, reply)
            if escalated:
                from django.db import transaction

                with transaction.atomic():
                    fresh = Conversation.objects.select_for_update().get(pk=conv.id)
                    if fresh.bot_state != "human":
                        services.escalate(fresh, reason="Bot IA: escalado a agente humano")
            return

        # --- Triage local (fallback) ---
        from apps.conversations.services import triage_process

        result = triage_process(text, conv.context or {}, conversation_id=conv.id)
        if result.updated_context is not None:
            new_ctx = {**(conv.context or {}), **result.updated_context}
            Conversation.objects.filter(pk=conv.id).update(context=new_ctx)
        services.post_bot_message(conv, result.reply)
        if result.should_escalate:
            from django.db import transaction

            with transaction.atomic():
                fresh = Conversation.objects.select_for_update().get(pk=conv.id)
                if fresh.bot_state != "human":
                    services.escalate(
                        fresh,
                        reason=result.escalation_reason or "Triaje N1: escalado a humano",
                    )

    async def cmd_typing(self, c):
        group = realtime.conv_public_group(self.conversation_id)
        await self.channel_layer.group_send(
            group,
            {
                "type": "event",
                "event": "typing",
                "sender": self.channel_name,
                "data": {
                    "role": "customer",
                    "is_typing": bool(c.get("is_typing")),
                    "conversation_id": self.conversation_id,
                },
            },
        )
        await self.channel_layer.group_send(
            realtime.conv_staff_group(self.conversation_id),
            {
                "type": "event",
                "event": "typing",
                "sender": self.channel_name,
                "data": {
                    "role": "customer",
                    "is_typing": bool(c.get("is_typing")),
                    "conversation_id": self.conversation_id,
                },
            },
        )

    async def cmd_sync(self, c):
        snapshot = await self._snapshot(int_arg(c, "after", required=False, minimum=0) or 0)
        await self.send_json({"type": "sync", "data": snapshot})


# ======================================================================= agente
class AgentConsumer(BaseConsumer):
    RATE = (40, 10.0)

    async def setup(self):
        self.groups_joined = set()
        user = self.scope.get("user")
        self.agent = await self._agent(user)
        if self.agent is None:
            await self.reject("jwt_invalido")
            return
        await self.join(realtime.AGENTS_GROUP, realtime.agent_group(self.agent.id))
        await self.accept()
        await database_sync_to_async(presence.connect)(self.agent.id)
        snapshot = await self._snapshot()
        for conv in snapshot["mine"]:
            await self.join(realtime.conv_public_group(conv["id"]), realtime.conv_staff_group(conv["id"]))
        await self.send_json({"type": "hello", "data": snapshot})

    @database_sync_to_async
    def _agent(self, user):
        if not user or not user.is_authenticated:
            return None
        return Agent.objects.select_related("user").filter(user=user).first()

    @database_sync_to_async
    def _snapshot(self):
        base = Conversation.objects.select_related(*services.CONV_RELATED)
        if self.agent.status == Agent.Status.OFFLINE:
            services.set_agent_status(self.agent, Agent.Status.ONLINE)
        mine = base.filter(assigned_agent=self.agent, status=Conversation.Status.ASSIGNED).order_by("-last_message_at")
        queue = base.filter(status=Conversation.Status.QUEUED).order_by("priority", "queued_at")[:200]
        agents = Agent.objects.select_related("user").exclude(status=Agent.Status.OFFLINE)
        return {
            "agent": {
                "id": self.agent.id,
                "name": self.agent.display_name,
                "level": self.agent.level,
                "status": self.agent.status,
                "is_supervisor": self.agent.is_supervisor,
                "max_concurrent": self.agent.max_concurrent,
            },
            "mine": [conversation_dict(c) for c in mine],
            "queue": [conversation_dict(c) for c in queue],
            "agents": [{"id": a.id, "name": a.display_name, "status": a.status, "level": a.level} for a in agents],
        }

    async def disconnect(self, code):
        await super().disconnect(code)
        agent = getattr(self, "agent", None)
        if agent and await database_sync_to_async(presence.disconnect)(agent.id) == 0:
            from .dispatch import BROKER_ERRORS
            from .tasks import mark_agent_offline_if_idle

            try:
                await database_sync_to_async(mark_agent_offline_if_idle.apply_async)(
                    args=[agent.id], countdown=settings.SUPPORT["AGENT_OFFLINE_GRACE"]
                )
            except BROKER_ERRORS:
                # El barrido requeue_orphaned_conversations cubre este caso.
                log.warning("No se pudo programar el paso a offline del agente %s", agent.id)

    # Eventos del channel layer: unirse/salir de grupos cuando hay asignación.
    async def event(self, msg):
        if msg.get("join"):
            cid = msg["join"]
            await self.join(realtime.conv_public_group(cid), realtime.conv_staff_group(cid))
        if msg.get("leave"):
            cid = msg["leave"]
            await self.leave(realtime.conv_public_group(cid), realtime.conv_staff_group(cid))
        await super().event(msg)

    # ---- comandos
    async def cmd_conversation_subscribe(self, c):
        cid = int_arg(c, "conversation_id")
        data = await self._conversation_detail(cid, int_arg(c, "after", required=False, minimum=0) or 0)
        await self.join(realtime.conv_public_group(cid), realtime.conv_staff_group(cid))
        return data

    async def cmd_conversation_unsubscribe(self, c):
        cid = int_arg(c, "conversation_id")
        mine = await database_sync_to_async(
            Conversation.objects.filter(pk=cid, assigned_agent=self.agent, status=Conversation.Status.ASSIGNED).exists
        )()
        if not mine:
            await self.leave(realtime.conv_public_group(cid), realtime.conv_staff_group(cid))

    @database_sync_to_async
    def _conversation_detail(self, cid: int, after: int):
        from apps.integrations.models import Correction

        conv = services.get_conversation(cid)
        msgs = conv.messages.select_related("agent__user").filter(id__gt=after).order_by("-id")[:300]
        return {
            "conversation": conversation_dict(conv),
            "messages": [message_dict(m) for m in reversed(list(msgs))],
            "events": [event_dict(e) for e in conv.events.order_by("-id")[:100]][::-1],
            "corrections": [
                x.as_dict() for x in Correction.objects.filter(conversation=conv).select_related("decided_by__user")
            ],
        }

    async def cmd_message_send(self, c):
        msg = await database_sync_to_async(services.post_agent_message)(
            int_arg(c, "conversation_id"),
            self.agent,
            body=str(c.get("body", ""))[:4000],
            internal=bool(c.get("internal")),
            client_msg_id=client_msg_id_arg(c),
        )
        return {"id": msg.id}

    async def cmd_typing(self, c):
        cid = int_arg(c, "conversation_id")
        await self.channel_layer.group_send(
            realtime.conv_public_group(cid),
            {
                "type": "event",
                "event": "typing",
                "sender": self.channel_name,
                "data": {
                    "role": "agent",
                    "name": self.agent.display_name,
                    "is_typing": bool(c.get("is_typing")),
                    "conversation_id": cid,
                },
            },
        )

    async def cmd_conversation_accept(self, c):
        conv = await database_sync_to_async(services.accept)(int_arg(c, "conversation_id"), self.agent)
        return {"id": conv.id}

    async def cmd_conversation_resolve(self, c):
        conv = await database_sync_to_async(services.resolve)(int_arg(c, "conversation_id"), self.agent)
        return {"id": conv.id}

    async def cmd_conversation_close(self, c):
        conv = await database_sync_to_async(services.close)(int_arg(c, "conversation_id"), self.agent)
        return {"id": conv.id}

    async def cmd_conversation_transfer(self, c):
        conv = await database_sync_to_async(services.transfer)(
            int_arg(c, "conversation_id"),
            self.agent,
            to_agent_id=int_arg(c, "to_agent_id", required=False),
            to_level=int_arg(c, "to_level", required=False, maximum=3),
            note=str(c.get("note", ""))[:2000],
        )
        return {"id": conv.id}

    async def cmd_correction_approve(self, c):
        from apps.integrations import services as corrections

        x = await database_sync_to_async(corrections.approve)(int_arg(c, "correction_id"), self.agent)
        return {"id": x.id}

    async def cmd_correction_reject(self, c):
        from apps.integrations import services as corrections

        x = await database_sync_to_async(corrections.reject)(
            int_arg(c, "correction_id"), self.agent, str(c.get("reason", ""))
        )
        return {"id": x.id}

    async def cmd_agent_status(self, c):
        await database_sync_to_async(services.set_agent_status)(self.agent, c.get("status"))
        return {"status": self.agent.status}
