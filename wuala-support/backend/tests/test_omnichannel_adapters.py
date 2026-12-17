"""U2 — adaptadores de WhatsApp y Messenger: parse, firma, render y funciones puras (PBT)."""

import httpx
import pytest
from hypothesis import given
from hypothesis import strategies as st

from apps.integrations.resilience import CircuitOpen, TransientError
from apps.omnichannel.adapters import base, get, graph, messenger, mock, whatsapp
from apps.omnichannel.adapters.base import (
    BUTTONS,
    LIST,
    QUICK_REPLIES,
    TEXT,
    SendError,
    layout,
    next_status,
    sign_meta,
    split_text,
    verify_meta_signature,
)
from apps.omnichannel.models import Channel

OPTS = [{"label": f"{i}. Opción {i}", "value": f"cat:{i}"} for i in range(1, 15)]


# ------------------------------------------------------------------ firma
def test_signature_valid_invalid_and_missing():
    body = b'{"object":"page"}'
    good = sign_meta("s3cret", body)
    assert verify_meta_signature("s3cret", body, good)
    assert verify_meta_signature("s3cret", body, good.upper().replace("SHA256=", "sha256="))
    assert not verify_meta_signature("otro", body, good)
    assert not verify_meta_signature("s3cret", body + b" ", good)
    assert not verify_meta_signature("s3cret", body, None)
    assert not verify_meta_signature("s3cret", body, "md5=abc")
    assert not verify_meta_signature("", body, good)


# ------------------------------------------------------------------ parse WhatsApp
def wa_doc(messages=(), statuses=(), contacts=(), phone_id="PN1"):
    value = {
        "messaging_product": "whatsapp",
        "metadata": {"phone_number_id": phone_id},
        "contacts": list(contacts),
        "messages": list(messages),
        "statuses": list(statuses),
    }
    return {
        "object": "whatsapp_business_account",
        "entry": [{"id": "W", "changes": [{"field": "messages", "value": value}]}],
    }


def test_whatsapp_parse_text_interactive_media_and_status():
    doc = wa_doc(
        messages=[
            {"from": "573001", "id": "wamid.1", "type": "text", "text": {"body": "hola"}},
            {
                "from": "573001",
                "id": "wamid.2",
                "type": "interactive",
                "interactive": {"type": "button_reply", "button_reply": {"id": "cat:1", "title": "1. Pedidos"}},
            },
            {
                "from": "573001",
                "id": "wamid.3",
                "type": "interactive",
                "interactive": {"type": "list_reply", "list_reply": {"id": "cat:5", "title": "5. Otro"}},
            },
            {"from": "573001", "id": "wamid.4", "type": "button", "button": {"payload": "yes", "text": "Sí"}},
            {"from": "573001", "id": "wamid.5", "type": "image", "image": {"id": "MEDIA1", "mime_type": "image/jpeg"}},
            {"from": "573001", "id": "wamid.6", "type": "location", "location": {"latitude": 1}},
            {"from": "573001", "id": "wamid.7", "type": "reaction", "reaction": {"emoji": "👍"}},
            {"from": "", "id": "wamid.8", "type": "text", "text": {"body": "sin remitente"}},
            "basura",
        ],
        statuses=[
            {"id": "wamid.OUT1", "status": "delivered", "recipient_id": "573001"},
            {"id": "wamid.OUT2", "status": "failed", "recipient_id": "573001", "errors": [{"title": "Re-engagement"}]},
            {"status": "read"},
        ],
        contacts=[{"wa_id": "573001", "profile": {"name": "Laura"}}],
    )
    assert whatsapp.entry_ids(doc) == ["PN1"]
    events = whatsapp.parse(doc)
    kinds = [(e.kind, e.external_id) for e in events]
    assert kinds == [
        ("message", "wamid.1"),
        ("message", "wamid.2"),
        ("message", "wamid.3"),
        ("message", "wamid.4"),
        ("message", "wamid.5"),
        ("message", "wamid.6"),
        ("status", "wamid.OUT1"),
        ("status", "wamid.OUT2"),
    ]
    text, button, row, template, image, location, delivered, failed = events
    assert text.text == "hola" and text.profile_name == "Laura" and text.thread_id == "573001"
    assert button.value == "cat:1" and row.value == "cat:5" and template.value == "yes"
    assert image.text == "📷 Imagen recibida" and image.media == {"type": "image", "id": "MEDIA1", "mime": "image/jpeg"}
    assert location.media == {"type": "location"}
    assert delivered.status == "delivered" and failed.error == "Re-engagement"
    assert image.as_payload()["media"]["id"] == "MEDIA1"


def test_whatsapp_parse_ignores_other_objects():
    assert whatsapp.parse({"object": "page"}) == []
    assert whatsapp.entry_ids([]) == []
    assert whatsapp.parse({"object": "whatsapp_business_account", "entry": [{"changes": [{"field": "x"}]}]}) == []


# ------------------------------------------------------------------ parse Messenger
def fb_doc(*items, page="PG1"):
    return {"object": "page", "entry": [{"id": page, "messaging": list(items)}]}


def test_messenger_parse_all_kinds():
    doc = fb_doc(
        {"sender": {"id": "PSID1"}, "message": {"mid": "m1", "text": "hola"}},
        {"sender": {"id": "PSID1"}, "message": {"mid": "m2", "text": "1", "quick_reply": {"payload": "cat:1"}}},
        {"sender": {"id": "PSID1"}, "message": {"mid": "m3", "attachments": [{"type": "image"}]}},
        {"sender": {"id": "PSID1"}, "message": {"mid": "m4", "attachments": [{"type": "rara"}]}},
        {"sender": {"id": "PSID1"}, "message": {"mid": "m5", "text": "eco", "is_echo": True}},
        {"sender": {"id": "PSID1"}, "message": {"mid": "m6"}},
        {"sender": {"id": "PSID1"}, "postback": {"payload": "nav:menu", "title": "Menú", "mid": "pb1"}},
        {"sender": {"id": "PSID1"}, "delivery": {"mids": ["m_OUT1"]}},
        {"sender": {"id": "PSID1"}, "read": {"watermark": 1700000000000}},
        {"sender": {}, "message": {"mid": "m7", "text": "sin psid"}},
    )
    assert messenger.entry_ids(doc) == ["PG1"]
    events = messenger.parse(doc)
    assert [e.external_id for e in events] == ["m1", "m2", "m3", "m4", "pb1", "m_OUT1", "read:PSID1:1700000000000"]
    assert events[1].value == "cat:1"
    assert events[2].media == {"type": "image"} and events[2].text == "📷 Imagen recibida"
    assert events[3].text == "🔗 Enlace recibido"
    assert events[4].value == "nav:menu" and events[4].text == "Menú"
    assert events[5].kind == "status" and events[5].status == "delivered"
    assert events[6].status == "read" and events[6].text == "1700000000000"
    assert messenger.parse({"object": "whatsapp_business_account"}) == []


# ------------------------------------------------------------------ render
def test_whatsapp_render_buttons_list_and_numbered():
    buttons = whatsapp.render("¿Se solucionó?", OPTS[:2])
    assert len(buttons) == 1 and buttons[0].body["interactive"]["type"] == "button"
    assert buttons[0].body["interactive"]["action"]["buttons"][0]["reply"] == {"id": "cat:1", "title": "1. Opción 1"}
    lst = whatsapp.render("Elige", OPTS[:6])
    rows = lst[0].body["interactive"]["action"]["sections"][0]["rows"]
    assert lst[0].body["interactive"]["type"] == "list" and len(rows) == 6
    text = whatsapp.render("Menú", OPTS[:12])
    assert text[0].body["type"] == "text" and "12. Opción 12" in text[0].body["text"]["body"]
    plain = whatsapp.render("Hola", [], author="Ana")
    assert plain[0].body["text"]["body"] == "*Ana*: Hola"
    long_interactive = whatsapp.render("x " * 700, OPTS[:2])
    assert long_interactive[0].body["type"] == "text" and long_interactive[-1].body["type"] == "interactive"
    assert whatsapp.render("", OPTS[:2])[0].body["interactive"]["body"]["text"] == "Elige una opción:"


def test_messenger_render_quick_replies_numbered_and_author():
    quick = messenger.render("Elige", OPTS[:13])
    assert len(quick[0].body["message"]["quick_replies"]) == 13
    assert quick[0].body["message"]["quick_replies"][0]["title"] == "1. Opción 1"
    numbered = messenger.render("Elige", OPTS)
    assert "quick_replies" not in numbered[0].body["message"] and "14. Opción 14" in numbered[0].body["message"]["text"]
    assert messenger.render("Hola", [], author="Ana")[0].body["message"]["text"] == "Ana: Hola"
    long = messenger.render("palabra " * 600, OPTS[:2])
    assert len(long) >= 3 and all(len(p.body["message"]["text"]) <= 2000 for p in long)
    assert "quick_replies" in long[-1].body["message"]


def test_numbered_keeps_existing_numbers_and_clip():
    assert base.numbered("T", [{"label": "Sin número"}]) == "T\n1. Sin número"
    assert base.clip("a" * 30, 20) == "a" * 19 + "…"
    assert get("whatsapp") is whatsapp and get("sms") is None


# ------------------------------------------------------------------ propiedades (PBT)
@given(st.sampled_from(["whatsapp", "messenger", "web"]), st.integers(min_value=-2, max_value=40))
def test_layout_always_respects_channel_limits(kind, n):
    style = layout(kind, n)
    assert style in {BUTTONS, LIST, QUICK_REPLIES, TEXT}
    if style == BUTTONS:
        assert kind == "whatsapp" and 1 <= n <= 3
    if style == LIST:
        assert kind == "whatsapp" and 4 <= n <= 10
    if style == QUICK_REPLIES:
        assert kind == "messenger" and 1 <= n <= 13


@given(st.text(alphabet=st.sampled_from("ab \n"), max_size=300), st.integers(min_value=1, max_value=40))
def test_split_text_parts_fit_and_round_trip(text, limit):
    parts = split_text(text, limit)
    assert parts and all(len(p) <= limit for p in parts)
    # Solo se pierde el separador del corte: sin espacios ni saltos, el contenido es idéntico.
    squash = lambda s: s.replace(" ", "").replace("\n", "")  # noqa: E731
    assert squash("".join(parts)) == squash(text)


def test_split_text_rejects_bad_limit():
    with pytest.raises(ValueError):
        split_text("x", 0)


STATUSES = ["pending", "sent", "delivered", "read", "failed", "blocked_window", "raro"]


@given(st.lists(st.sampled_from(STATUSES), max_size=12))
def test_next_status_is_monotonic_and_terminal_states_absorb(events):
    current = "pending"
    order = base.ORDER
    for incoming in events:
        new = next_status(current, incoming)
        if current in base.TERMINAL:
            assert new == current
        elif new in order and current in order:
            assert order[new] >= order[current]
        current = new
    assert next_status("read", "failed") == "read"
    assert next_status("sent", "failed") == "failed"


# ------------------------------------------------------------------ envío (Graph simulada)
@pytest.fixture
def wa_channel(db, monkeypatch):
    monkeypatch.setenv("WA_TOKEN_T", "tok")
    return Channel.objects.create(
        kind="whatsapp",
        name="WA",
        external_id="PN1",
        token_env="WA_TOKEN_T",
        app_secret_env="WA_SECRET_T",
        verify_token_env="WA_VERIFY_T",
    )


def test_send_success_and_error_classification(wa_channel):
    mock.SENT.clear()
    result = whatsapp.send(wa_channel, "573001", whatsapp.render("hola", [])[0])
    assert result.external_id.startswith("wamid.MOCK")
    assert mock.SENT[-1]["body"]["to"] == "573001"
    with pytest.raises(TransientError):
        whatsapp.send(wa_channel, "ERR1", whatsapp.render("hola", [])[0])
    for to, category in (("BAD1", "recipient"), ("AUTH1", "permanent"), ("OLD1", "window")):
        with pytest.raises(SendError) as info:
            whatsapp.send(wa_channel, to, whatsapp.render("hola", [])[0])
        assert info.value.category == category


def test_send_without_token_is_permanent(wa_channel, monkeypatch):
    monkeypatch.delenv("WA_TOKEN_T")
    with pytest.raises(SendError) as info:
        whatsapp.send(wa_channel, "573001", whatsapp.render("hola", [])[0])
    assert info.value.code == "missing_credentials"


def test_network_error_is_transient_and_opens_breaker(wa_channel):
    def boom(request):
        raise httpx.ConnectError("caído")

    client = httpx.Client(transport=httpx.MockTransport(boom), timeout=1)
    for _ in range(5):
        with pytest.raises(TransientError):
            whatsapp.send(wa_channel, "573001", whatsapp.render("hola", [])[0], client=client)
    with pytest.raises(CircuitOpen):
        whatsapp.send(wa_channel, "573001", whatsapp.render("hola", [])[0], client=client)


def test_classify_and_messenger_send(db, monkeypatch):
    assert graph.classify(500, {}).category == "transient"
    assert graph.classify(400, {"error": {"code": 100}}).code == "meta_100"
    assert graph.classify(403, {}).category == "permanent"
    assert graph.classify(400, "no-json").category == "permanent"
    monkeypatch.setenv("FB_TOKEN_T", "tok")
    page = Channel.objects.create(kind="messenger", name="FB", external_id="PG1", token_env="FB_TOKEN_T")
    result = messenger.send(page, "PSID1", messenger.render("hola", [])[0])
    assert result.external_id.startswith("m_MOCK")
    assert mock.SENT[-1]["body"]["recipient"] == {"id": "PSID1"}


def test_mock_rejects_invalid_json():
    resp = mock.transport().handle_request(httpx.Request("POST", "https://graph/x", content=b"{"))
    assert resp.status_code == 400


def test_graph_real_transport_and_non_json_error(wa_channel, settings):
    settings.CHANNELS_PLATFORM = {**settings.CHANNELS_PLATFORM, "MOCK_TRANSPORT": False}
    assert graph._transport() is None
    client = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(400, text="<html>")), timeout=1)
    with pytest.raises(SendError) as info:
        graph.post(wa_channel, "PN1/messages", {}, client=client)
    assert info.value.code == "meta_400"
    ok = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=[1])), timeout=1)
    assert graph.post(wa_channel, "PN1/messages", {}, client=ok) == {}
