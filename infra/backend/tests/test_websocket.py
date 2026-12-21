import pytest
from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.ws_auth import make_widget_token
from apps.conversations import services
from config.asgi import application

pytestmark = pytest.mark.django_db(transaction=True)


async def receive_until(comm, kind, limit=30):
    for _ in range(limit):
        msg = await comm.receive_json_from(timeout=3)
        if msg["type"] == kind:
            return msg
    raise AssertionError(f"no llegó {kind}")


async def test_customer_and_agent_realtime(seeded, agent):
    conv = await database_sync_to_async(services.open_conversation)(name="Cliente WS")
    customer = WebsocketCommunicator(
        application, f"/ws/chat/?token={make_widget_token(conv.id)}", headers=[(b"origin", b"http://localhost")]
    )
    ok, _ = await customer.connect()
    assert ok
    hello = await receive_until(customer, "hello")
    assert len(hello["data"]["messages"]) == 2  # bienvenida + menú

    token = await database_sync_to_async(lambda: str(AccessToken.for_user(agent.user)))()
    desk = WebsocketCommunicator(application, f"/ws/agent/?token={token}", headers=[(b"origin", b"http://localhost")])
    ok, _ = await desk.connect()
    assert ok
    assert (await receive_until(desk, "hello"))["data"]["agent"]["id"] == agent.id

    await customer.send_json_to({"type": "message.send", "body": "asesor", "client_msg_id": "c1", "ref": 1})
    assigned = await receive_until(desk, "conversation.assigned")
    assert assigned["data"]["id"] == conv.id

    await desk.send_json_to({"type": "message.send", "conversation_id": conv.id, "body": "Hola, soy Ana", "ref": 7})
    for _ in range(30):
        msg = await customer.receive_json_from(timeout=3)
        if msg["type"] == "message.new" and msg["data"]["sender_type"] == "agent":
            assert msg["data"]["body"] == "Hola, soy Ana"
            break
    else:
        raise AssertionError("el cliente no recibió el mensaje del agente")

    await desk.send_json_to({"type": "message.send", "conversation_id": conv.id, "body": "secreto", "internal": True})
    await desk.send_json_to({"type": "ping", "t": 1})
    await receive_until(desk, "pong")
    # la nota interna nunca llega al cliente
    while not await customer.receive_nothing(timeout=0.3):
        msg = await customer.receive_json_from()
        assert msg["data"].get("body") != "secreto"

    await customer.disconnect()
    await desk.disconnect()


async def test_rejects_bad_tokens(db):
    comm = WebsocketCommunicator(application, "/ws/chat/?token=falso", headers=[(b"origin", b"http://localhost")])
    ok, code = await comm.connect()
    assert not ok
    comm = WebsocketCommunicator(application, "/ws/agent/?token=falso", headers=[(b"origin", b"http://localhost")])
    ok, code = await comm.connect()
    assert not ok
