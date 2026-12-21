#!/usr/bin/env python3
"""
Prueba de humo de punta a punta (RF-07) contra el backend ASGI REAL.

Levanta uvicorn en un puerto libre con una BD SQLite temporal (migrate + seed demo),
y actúa como cliente (widget) y como agentes (panel) por HTTP y WebSocket.

    python scripts/smoke_e2e.py            # con el python del venv del backend
Sale con código 0 si todos los escenarios pasan; imprime un resumen por escenario.
"""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import itertools
import json
import os
import socket
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import httpx
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "infra" / "backend"
PASSWORD = "wuala1234"  # noqa: S105 - credencial de los usuarios DEMO locales
TIMEOUT = 15
# U2: valores de prueba del smoke (no son credenciales reales).
META_SECRET = "smoke-app-secret"  # noqa: S105
META_VERIFY = "smoke-verify"  # noqa: S105
WIDGET_ORIGIN = "http://localhost:5173"
HOST_ORIGIN = "https://www.wuala.com"


# ------------------------------------------------------------------ infraestructura
def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def smoke_env(db_path: Path) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DJANGO_", "REDIS_", "DATABASE_", "CELERY_"))}
    env.update(
        DJANGO_SETTINGS_MODULE="config.settings",
        DJANGO_ENV="local",
        DJANGO_DEBUG="0",
        DATABASE_URL=f"sqlite:///{db_path.as_posix()}",
        CELERY_TASK_ALWAYS_EAGER="1",
        LOG_FORMAT="plain",
        AI_PROVIDER="kb",
        INTEGRATIONS_MODE="mock",
        PYTHONIOENCODING="utf-8",
        # amendment-1: callback al servidor HTTP local del smoke y rate alto para la prueba de carga.
        CALLBACK_ALLOW_HOSTS="127.0.0.1",
        INGEST_RATE="100000/m",
        # U2: Graph API de Meta simulada y credenciales de prueba de los canales del smoke.
        CHANNELS_MOCK_TRANSPORT="1",
        CHANNELS_SEND_RETRY_BASE_S="0",
        CHANNELS_SEND_RETRY_CAP_S="0",
        SMOKE_WA_TOKEN="smoke-token",
        SMOKE_WA_SECRET=META_SECRET,
        SMOKE_WA_VERIFY=META_VERIFY,
        WIDGET_PUBLIC_URL=WIDGET_ORIGIN,
    )
    return env


@contextlib.contextmanager
def backend_server():
    with tempfile.TemporaryDirectory(prefix="wuala-smoke-", ignore_cleanup_errors=True) as tmp:
        env = smoke_env(Path(tmp) / "smoke.sqlite3")
        for cmd in (["migrate", "--noinput"], ["seed_support", "--demo"]):
            subprocess.run(  # noqa: S603 - comando fijo
                [sys.executable, "manage.py", *cmd], cwd=BACKEND, env=env, check=True, capture_output=True
            )
        port = free_port()
        log = open(Path(tmp) / "uvicorn.log", "wb")  # noqa: SIM115
        proc = subprocess.Popen(  # noqa: S603
            [sys.executable, "-m", "uvicorn", "config.asgi:application", "--host", "127.0.0.1", "--port", str(port)],
            cwd=BACKEND,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        base = f"http://127.0.0.1:{port}"
        try:
            deadline = time.monotonic() + 30
            while True:
                try:
                    if httpx.get(f"{base}/health/", timeout=1).status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                if proc.poll() is not None or time.monotonic() > deadline:
                    log.flush()
                    raise RuntimeError(
                        "uvicorn no arrancó:\n" + (Path(tmp) / "uvicorn.log").read_text("utf-8", "replace")
                    )
                time.sleep(0.2)
            yield base
        finally:
            proc.terminate()
            with contextlib.suppress(subprocess.TimeoutExpired):
                proc.wait(10)
            if proc.poll() is None:
                proc.kill()
            log.close()


class WS:
    """Cliente WS síncrono con buzón: permite esperar eventos por predicado."""

    _refs = itertools.count(1)

    def __init__(self, url: str, origin: str):
        self.conn = connect(url, origin=origin, open_timeout=TIMEOUT).__enter__()
        self.inbox: list[dict] = []

    def close(self):
        self.conn.__exit__(None, None, None)

    def _pull(self, timeout: float) -> dict | None:
        try:
            return json.loads(self.conn.recv(timeout=timeout))
        except TimeoutError:
            return None

    def wait(self, pred: Callable[[dict], bool], what: str, timeout: float = TIMEOUT) -> dict:
        for i, msg in enumerate(self.inbox):
            if pred(msg):
                return self.inbox.pop(i)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            msg = self._pull(deadline - time.monotonic())
            if msg is None:
                break
            if pred(msg):
                return msg
            self.inbox.append(msg)
        raise AssertionError(f"no llegó: {what}")

    def request(self, type_: str, **payload) -> dict:
        ref = next(self._refs)
        self.conn.send(json.dumps({"type": type_, "ref": ref, **payload}))
        ack = self.wait(lambda m: m.get("type") == "ack" and m.get("ref") == ref, f"ack de {type_}")
        if not ack.get("ok"):
            raise AssertionError(f"{type_} rechazado: {ack}")
        return ack.get("data") or {}

    def drain(self, seconds: float) -> list[dict]:
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            msg = self._pull(left)
            if msg is None:
                break
            self.inbox.append(msg)
        return self.inbox


def is_new_message(pred: Callable[[dict], bool]) -> Callable[[dict], bool]:
    return lambda m: m.get("type") == "message.new" and pred(m["data"])


def bot_says(text: str) -> Callable[[dict], bool]:
    return is_new_message(lambda d: d["sender_type"] == "bot" and text in d["body"])


class Customer:
    def __init__(self, base: str, name: str):
        resp = httpx.post(f"{base}/api/widget/session/", json={"name": name, "email": "smoke@test.co"}, timeout=TIMEOUT)
        resp.raise_for_status()
        data = resp.json()
        self.conversation_id = data["conversation_id"]
        ws_base = base.replace("http", "ws", 1)
        self.ws = WS(f"{ws_base}/ws/chat/?token={data['token']}", origin=base)
        self.ws.wait(lambda m: m["type"] == "hello", "hello del cliente")

    def say(self, body: str, value: str | None = None) -> None:
        payload = {"body": body, "client_msg_id": uuid.uuid4().hex}
        if value:
            payload["value"] = value
        self.ws.request("message.send", **payload)

    def expect_bot(self, text: str) -> dict:
        return self.ws.wait(bot_says(text), f"bot: «{text}»")["data"]


class Agent:
    def __init__(self, base: str, username: str):
        resp = httpx.post(f"{base}/api/auth/token/", json={"username": username, "password": PASSWORD}, timeout=TIMEOUT)
        assert resp.status_code == 200, f"login {username}: {resp.status_code}"
        self.token = resp.json()["access"]
        self.http = httpx.Client(base_url=base, headers={"Authorization": f"Bearer {self.token}"}, timeout=TIMEOUT)
        ws_base = base.replace("http", "ws", 1)
        self.ws = WS(f"{ws_base}/ws/agent/?token={self.token}", origin=base)
        hello = self.ws.wait(lambda m: m["type"] == "hello", f"hello de {username}")
        self.id = hello["data"]["agent"]["id"]
        self.ws.request("agent.status", status="online")

    def conversation(self, conv_id: int) -> dict:
        rows = self.http.get("/api/conversations/", params={"q": str(conv_id)}).json()
        return next(c for c in rows if c["id"] == conv_id)

    def events(self, conv_id: int) -> list[dict]:
        return self.http.get(f"/api/conversations/{conv_id}/events/").json()

    def wait_assigned(self, conv_id: int, timeout: float = TIMEOUT) -> None:
        self.ws.wait(
            lambda m: m["type"] == "conversation.assigned" and m["data"]["id"] == conv_id,
            f"asignación de {conv_id}",
            timeout,
        )


# ------------------------------------------------------------------ escenarios
def s1_health(base: str, ctx: dict) -> str:
    live = httpx.get(f"{base}/health/", timeout=TIMEOUT)
    ready = httpx.get(f"{base}/api/health/ready/", timeout=TIMEOUT)
    assert live.status_code == 200 and live.content, live.text
    assert ready.status_code == 200 and ready.json()["status"] == "ready", ready.text
    assert "Content-Security-Policy" in ready.headers and "X-Request-ID" in ready.headers
    return f"ready={ready.json()['checks']}"


def s2_login(base: str, ctx: dict) -> str:
    ctx["ana"] = Agent(base, "ana")
    bad = httpx.post(f"{base}/api/auth/token/", json={"username": "ana", "password": "mala"}, timeout=TIMEOUT)
    assert bad.status_code == 401, bad.status_code
    return f"ana id={ctx['ana'].id}; credencial errónea → 401"


def s3_informative(base: str, ctx: dict) -> str:
    c = Customer(base, "Smoke Info")
    c.say("Técnica", "cat:tecnica")
    c.say("2")
    c.expect_bot("Wi-Fi")
    c.expect_bot("¿Se solucionó tu caso?")
    c.say("sí")
    c.expect_bot("¿Cómo calificarías")
    c.say("5 estrellas", "csat:5")
    c.expect_bot("¡Gracias por tu calificación!")
    conv = ctx["ana"].conversation(c.conversation_id)
    assert conv["status"] == "closed" and conv.get("csat") == 5, conv
    c.ws.close()
    return f"conv {c.conversation_id} cerrada con CSAT 5"


def s4_auto_cancel(base: str, ctx: dict) -> str:
    c = Customer(base, "Smoke Cancel")
    c.say("2")
    c.say("Cancelación de pedido", "topic:cancelacion-pedido")
    c.say("wu-1235")
    c.expect_bot("fue cancelado")
    steps = [e["data"].get("step") for e in ctx["ana"].events(c.conversation_id) if e["kind"] == "integration.step"]
    assert steps == ["getOrder", "getGrillaManagement", "cancelOrder"], steps
    c.ws.close()
    return f"pasos {steps}"


def s5_approval(base: str, ctx: dict) -> str:
    ana: Agent = ctx["ana"]
    c = Customer(base, "Smoke Aprobación")
    c.say("2")
    c.say("1")
    c.say("WU-1234")
    c.expect_bot("quedó en validación")
    ana.wait_assigned(c.conversation_id)
    detail = ana.ws.request("conversation.subscribe", conversation_id=c.conversation_id)
    proposed = [x for x in detail["corrections"] if x["status"] == "proposed"]
    assert len(proposed) == 1, detail["corrections"]
    ana.ws.request("correction.approve", correction_id=proposed[0]["id"])
    c.expect_bot("después de validarlo")
    ana.ws.wait(
        lambda m: m["type"] == "correction.updated" and m["data"]["status"] == "executed", "corrección ejecutada"
    )
    ana.ws.request("conversation.resolve", conversation_id=c.conversation_id)
    c.ws.close()
    return f"corrección {proposed[0]['id']} proposed → executed"


def s6_api_down(base: str, ctx: dict) -> str:
    c = Customer(base, "Smoke Caída")
    c.say("2")
    c.say("1")
    c.say("ERR-1001")
    c.expect_bot("Te voy a comunicar con un asesor")
    conv = ctx["ana"].conversation(c.conversation_id)
    assert conv["status"] in {"queued", "assigned"}, conv
    kinds = [e["kind"] for e in ctx["ana"].events(c.conversation_id)]
    assert "conversation.escalated" in kinds, kinds
    if conv["status"] == "assigned":
        ctx["ana"].ws.request("conversation.resolve", conversation_id=c.conversation_id)
    c.ws.close()
    return f"escalado ({conv['escalation_reason']})"


def s7_human(base: str, ctx: dict) -> str:
    ana: Agent = ctx["ana"]
    carlos = Agent(base, "carlos")
    c = Customer(base, "Smoke Humano")
    c.say("Hablar con un asesor", "nav:human")  # botón del widget
    assigned_to = None
    deadline = time.monotonic() + TIMEOUT
    while assigned_to is None and time.monotonic() < deadline:  # se asigna al de menor carga
        for agent in (ana, carlos):
            with contextlib.suppress(AssertionError):
                agent.wait_assigned(c.conversation_id, timeout=0.2)
                assigned_to = agent
                break
    assert assigned_to is not None, "nadie recibió la asignación"
    other = carlos if assigned_to is ana else ana
    assigned_to.ws.request("message.send", conversation_id=c.conversation_id, body="Hola, te ayudo")
    c.ws.wait(is_new_message(lambda d: d["sender_type"] == "agent" and d["body"] == "Hola, te ayudo"), "msg agente")
    assigned_to.ws.request("message.send", conversation_id=c.conversation_id, body="nota-secreta", internal=True)
    leaked = [m for m in c.ws.drain(1.5) if m.get("type") == "message.new" and m["data"]["body"] == "nota-secreta"]
    assert not leaked, "¡la nota interna llegó al cliente!"
    assigned_to.ws.request(
        "conversation.transfer", conversation_id=c.conversation_id, to_agent_id=other.id, note="te lo paso"
    )
    other.wait_assigned(c.conversation_id)
    other.ws.request("conversation.resolve", conversation_id=c.conversation_id)
    c.expect_bot("¿Cómo calificarías")
    c.say("4", "csat:4")
    c.expect_bot("¡Gracias por tu calificación!")
    conv = other.conversation(c.conversation_id)
    assert conv["status"] == "closed" and conv.get("csat") == 4, conv
    c.ws.close()
    carlos.ws.close()
    return f"asignado a {assigned_to.id} → transferido a {other.id} → resuelto → CSAT 4; nota interna no filtrada"


# ------------------------------------------------------------------ amendment-1 (U1): plataforma de integración
def sign(secret: str, ts: int, body: bytes) -> str:
    return "sha256=" + hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()


class Hook:
    """Cliente de una integración: webhook firmado con token Bearer."""

    def __init__(self, base: str, token: str, secret: str):
        self.http = httpx.Client(base_url=base, headers={"Authorization": f"Bearer {token}"}, timeout=TIMEOUT)
        self.secret = secret

    def send(self, doc: dict, key: str, *, ts: int | None = None, headers: dict | None = None) -> httpx.Response:
        body = json.dumps(doc).encode()
        ts = int(time.time()) if ts is None else ts
        hdrs = headers or {"X-WS-Timestamp": str(ts), "X-WS-Signature": sign(self.secret, ts, body)}
        hdrs = {**hdrs, "Idempotency-Key": key, "Content-Type": "application/json"}
        return self.http.post("/api/v1/hooks/inbound/", content=body, headers=hdrs)

    def status(self, request_id: str) -> dict:
        return self.http.get(f"/api/v1/hooks/requests/{request_id}/").json()


class CallbackSink:
    """Servidor HTTP local que recibe los callbacks firmados."""

    def __init__(self):
        received = self.received = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802 - API de http.server
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                received.append((dict(self.headers), body))
                self.send_response(204)
                self.end_headers()

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/cb"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def wait(self, timeout: float = TIMEOUT) -> tuple[dict, bytes]:
        deadline = time.monotonic() + timeout
        while not self.received and time.monotonic() < deadline:
            time.sleep(0.05)
        assert self.received, "no llegó el callback"
        return self.received[-1]

    def close(self):
        self.server.shutdown()


def s8_integration(base: str, ctx: dict) -> str:
    admin = Agent(base, "admin")
    ctx["admin"] = admin
    resp = admin.http.post(
        "/api/v1/integrations/", json={"name": "smoke-wuala", "kind": "wuala", "require_signature": True}
    )
    assert resp.status_code == 201, resp.text
    integ = resp.json()
    scopes = ["hooks:write", "requests:read", "contracts:validate", "contracts:execute"]
    tok = admin.http.post(f"/api/v1/integrations/{integ['id']}/tokens/", json={"scopes": scopes})
    assert tok.status_code == 201, tok.text
    ctx["hook"] = Hook(base, tok.json()["token"], integ["signing_secret"])
    return f"integración {integ['id']} + token {tok.json()['record']['token']}"


def s9_validate(base: str, ctx: dict) -> str:
    hook: Hook = ctx["hook"]
    doc = {"type": "contract.validate", "data": {"contract": "order.cancel", "input": {"order_id": "A1235"}}}
    resp = hook.send(doc, "smoke-validate-1")
    assert resp.status_code == 202, resp.text
    ctx["validate"] = (doc, resp.json()["request_id"])
    st = hook.status(resp.json()["request_id"])
    assert st["status"] == "done" and st["result"]["status"] == "valid", st
    return f"{resp.json()['request_id'][:8]} → done/valid"


def s10_idempotency_replay(base: str, ctx: dict) -> str:
    hook: Hook = ctx["hook"]
    doc, request_id = ctx["validate"]
    again = hook.send(doc, "smoke-validate-1", ts=int(time.time()) - 2)
    assert again.status_code == 200 and again.json()["request_id"] == request_id, again.text
    body = json.dumps(doc).encode()
    ts = int(time.time()) - 3
    headers = {"X-WS-Timestamp": str(ts), "X-WS-Signature": sign(hook.secret, ts, body)}
    assert hook.send(doc, "smoke-replay-a", headers=headers).status_code == 202
    replay = hook.send(doc, "smoke-replay-b", headers=headers)
    assert replay.status_code == 401 and replay.json()["error"]["code"] == "replayed", replay.text
    return "duplicado → 200 mismo id; firma repetida → 401 replayed"


def s11_execute_approval(base: str, ctx: dict) -> str:
    hook: Hook = ctx["hook"]
    admin: Agent = ctx["admin"]
    sink = CallbackSink()
    try:
        doc = {
            "type": "contract.execute",
            "data": {"contract": "order.cancel", "input": {"order_id": "A1235", "reason": "smoke"}},
            "callback_url": sink.url,
        }
        resp = hook.send(doc, "smoke-exec-1")
        assert resp.status_code == 202, resp.text
        request_id = resp.json()["request_id"]
        st = hook.status(request_id)
        assert st["status"] == "processing" and st["result"]["execution"] == "pending_approval", st
        conv_id = st["result"]["conversation_id"]
        detail = admin.ws.request("conversation.subscribe", conversation_id=conv_id)
        proposed = [x for x in detail["corrections"] if x["status"] == "proposed"]
        assert len(proposed) == 1, detail["corrections"]
        admin.ws.request("correction.approve", correction_id=proposed[0]["id"])
        deadline = time.monotonic() + TIMEOUT
        while (st := hook.status(request_id))["status"] != "done" and time.monotonic() < deadline:
            time.sleep(0.1)
        assert st["status"] == "done" and st["result"]["execution"] == "executed", st
        headers, body = sink.wait()
        lower = {k.lower(): v for k, v in headers.items()}
        expected = sign(hook.secret, int(lower["x-ws-timestamp"]), body)
        assert hmac.compare_digest(expected, lower["x-ws-signature"]), "firma del callback inválida"
        assert json.loads(body)["result"]["execution"] == "executed"
    finally:
        sink.close()
    return f"caso {conv_id} → aprobado → executed; callback firmado recibido"


def s12_alert(base: str, ctx: dict) -> str:
    hook: Hook = ctx["hook"]
    admin: Agent = ctx["admin"]
    doc = {"type": "alert.raise", "data": {"kind": "smoke", "severity": "warning", "message": "Alerta de smoke"}}
    assert hook.send(doc, "smoke-alert-1").status_code == 202
    event = admin.ws.wait(lambda m: m.get("type") == "alert" and m["data"]["kind"] == "external.smoke", "evento alert")
    return f"alerta {event['data']['id']} por WS"


def s13_latency(base: str, ctx: dict) -> str:
    hook: Hook = ctx["hook"]
    samples = []
    for i in range(200):  # cuerpo distinto por pedido: misma firma en el mismo segundo sería un replay
        doc = {
            "type": "alert.raise",
            "data": {"kind": "load", "severity": "info", "message": "carga", "data": {"i": i}},
        }
        t0 = time.perf_counter()
        resp = hook.send(doc, f"smoke-load-{i}")
        samples.append((time.perf_counter() - t0) * 1000)
        assert resp.status_code == 202, resp.text
    p95 = statistics.quantiles(samples, n=100)[94]
    metrics = ctx["admin"].http.get("/api/v1/ops/metrics").json()["metrics"]
    server_p95 = metrics["latency_ms"]["ingest"]["p95"]
    # NFR-R1 mide la aceptación (servidor). El cliente incluye además el procesamiento, que en
    # el smoke corre en línea (Celery eager); en producción lo hace el worker de la cola `ingest`.
    assert server_p95 is not None and server_p95 <= 50, f"p95 de aceptación {server_p95} ms > 50 ms"
    return (
        f"200 webhooks: aceptación p95 ≤ {server_p95} ms (servidor); "
        f"cliente con procesamiento eager p50 {statistics.median(samples):.1f} ms, p95 {p95:.1f} ms"
    )


# ------------------------------------------------------------------ amendment-1 (U2): omnicanal y widget
def wa_doc(mid: str, sender: str, text: str = "", *, status: str = "", status_id: str = "") -> dict:
    value: dict = {
        "metadata": {"phone_number_id": "SMOKE-PN"},
        "contacts": [{"wa_id": sender, "profile": {"name": "Laura Smoke"}}],
    }
    if text:
        value["messages"] = [{"from": sender, "id": mid, "type": "text", "text": {"body": text}}]
    if status:
        value["statuses"] = [{"id": status_id, "status": status, "recipient_id": sender}]
    return {"object": "whatsapp_business_account", "entry": [{"changes": [{"field": "messages", "value": value}]}]}


def meta_post(base: str, doc: dict, secret: str = META_SECRET) -> httpx.Response:
    body = json.dumps(doc).encode()
    sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    headers = {"Content-Type": "application/json", "X-Hub-Signature-256": sig}
    return httpx.post(f"{base}/api/v1/channels/whatsapp/webhook/", content=body, headers=headers, timeout=TIMEOUT)


def thread_deliveries(admin: Agent, sender: str) -> tuple[int, list[dict]]:
    rows = admin.http.get("/api/conversations/", params={"q": "Laura Smoke", "limit": 200}).json()
    conv = next(c for c in rows if c.get("channel") and c["customer"]["phone"] == sender)
    return conv["id"], admin.http.get(f"/api/v1/conversations/{conv['id']}/deliveries").json()["results"]


def s14_meta_verify(base: str, ctx: dict) -> str:
    admin: Agent = ctx["admin"]
    body = {
        "kind": "whatsapp",
        "name": "WhatsApp Smoke",
        "external_id": "SMOKE-PN",
        "token_env": "SMOKE_WA_TOKEN",
        "app_secret_env": "SMOKE_WA_SECRET",
        "verify_token_env": "SMOKE_WA_VERIFY",
    }
    resp = admin.http.post("/api/v1/channels/", json=body)
    assert resp.status_code == 201, resp.text
    assert all(resp.json()["env_present"].values()), resp.json()
    assert META_SECRET not in resp.text, "la API expuso un secreto"
    params = {"hub.mode": "subscribe", "hub.verify_token": META_VERIFY, "hub.challenge": "1158201444"}
    ok = httpx.get(f"{base}/api/v1/channels/whatsapp/webhook/", params=params, timeout=TIMEOUT)
    assert ok.status_code == 200 and ok.text == "1158201444", ok.text
    bad = httpx.get(f"{base}/api/v1/channels/whatsapp/webhook/", params={**params, "hub.verify_token": "x"})
    assert bad.status_code == 403
    return "canal creado (sin secretos en la API); challenge 200, token falso 403"


def s15_whatsapp_bot(base: str, ctx: dict) -> str:
    admin: Agent = ctx["admin"]
    assert meta_post(base, wa_doc("wamid.SMOKE1", "573009990001", "hola"), secret="falso").status_code == 401
    resp = meta_post(base, wa_doc("wamid.SMOKE1", "573009990001", "hola"))
    assert resp.status_code == 200 and resp.json() == {"accepted": 1}, resp.text
    again = meta_post(base, wa_doc("wamid.SMOKE1", "573009990001", "hola"))  # Meta reenvía
    assert again.json() == {"accepted": 0}, again.text
    conv_id, deliveries = thread_deliveries(admin, "573009990001")
    assert [d["status"] for d in deliveries] == ["sent", "sent"], deliveries
    ctx["wa_delivery"] = deliveries[-1]["external_id"]
    return f"caso {conv_id}: firma falsa 401, reenvío sin duplicar, saludo + menú enviados (lista)"


def s16_status_read(base: str, ctx: dict) -> str:
    admin: Agent = ctx["admin"]
    doc = wa_doc("", "573009990001", status="read", status_id=ctx["wa_delivery"])
    assert meta_post(base, doc).json() == {"accepted": 1}
    _, deliveries = thread_deliveries(admin, "573009990001")
    assert deliveries[-1]["status"] == "read", deliveries
    return "acuse read aplicado (sent → read)"


def s17_window(base: str, ctx: dict) -> str:
    admin: Agent = ctx["admin"]
    assert meta_post(base, wa_doc("wamid.SMOKE2", "57300OLD0002", "hola")).status_code == 200
    _, deliveries = thread_deliveries(admin, "57300OLD0002")
    assert {d["status"] for d in deliveries} == {"blocked_window"}, deliveries
    return "Meta 131047 → blocked_window + nota interna"


def s18_widget(base: str, ctx: dict) -> str:
    admin: Agent = ctx["admin"]
    draft = {"allowed_origins": [HOST_ORIGIN], "texts": {"title": "Soporte Smoke"}}
    resp = admin.http.post("/api/v1/widgets/", json={"name": "Widget Smoke", "draft": draft})
    assert resp.status_code == 201, resp.text
    widget = resp.json()
    pub = admin.http.post(f"/api/v1/widgets/{widget['id']}/publish")
    assert pub.status_code == 200 and pub.json()["version"] == 1, pub.text
    key = widget["public_key"]
    ctx["widget_key"] = key
    cfg = httpx.get(f"{base}/api/v1/widget/{key}/config", headers={"Origin": HOST_ORIGIN}, timeout=TIMEOUT)
    assert cfg.status_code == 200 and cfg.json()["texts"]["title"] == "Soporte Smoke", cfg.text
    assert cfg.headers["access-control-allow-origin"] == HOST_ORIGIN and "allowed_origins" not in cfg.text
    again = httpx.get(f"{base}/api/v1/widget/{key}/config", headers={"If-None-Match": cfg.headers["etag"]})
    assert again.status_code == 304
    frame = httpx.get(f"{base}/embed/frame/{key}/", timeout=TIMEOUT)
    csp = frame.headers["content-security-policy"]
    assert frame.status_code == 200 and f"frame-ancestors {HOST_ORIGIN}" in csp, csp
    assert "x-frame-options" not in frame.headers and 'id="ws-embed-config"' in frame.text
    return f"{key} v1: config ETag/304 + CORS por origen; iframe con frame-ancestors {HOST_ORIGIN}"


def s19_widget_session(base: str, ctx: dict) -> str:
    key = ctx["widget_key"]
    url = f"{base}/api/widget/session/"
    foreign = httpx.post(
        url, json={"name": "X", "widget_key": key, "host_origin": "https://evil.com"}, headers={"Origin": WIDGET_ORIGIN}
    )
    assert foreign.status_code == 403 and foreign.json()["code"] == "origin_not_allowed", foreign.text
    ok = httpx.post(
        url,
        json={"name": "Visitante", "widget_key": key, "host_origin": HOST_ORIGIN},
        headers={"Origin": WIDGET_ORIGIN},
    )
    assert ok.status_code == 201, ok.text
    ident = httpx.patch(f"{base}/api/widget/customer/", json={"token": ok.json()["token"], "name": "Laura Web"})
    assert ident.status_code == 200 and ident.json()["verified"] is False, ident.text
    return "origen ajeno 403; origen publicado 201; identify → no verificado"


SCENARIOS = [
    ("1 health/readiness", s1_health),
    ("2 login JWT", s2_login),
    ("3 flujo informativo + CSAT", s3_informative),
    ("4 cancelación automática WU-1235", s4_auto_cancel),
    ("5 corrección con aprobación WU-1234", s5_approval),
    ("6 API caída ERR-1001 → escala", s6_api_down),
    ("7 humano: asignación, nota interna, transferencia, CSAT", s7_human),
    ("8 integración + token por API de supervisor", s8_integration),
    ("9 webhook firmado contract.validate A1235", s9_validate),
    ("10 idempotencia 200 + replay de firma 401", s10_idempotency_replay),
    ("11 contract.execute order.cancel → aprobación → callback", s11_execute_approval),
    ("12 alert.raise → evento WS alert", s12_alert),
    ("13 latencia: 200 webhooks p95 < 50 ms", s13_latency),
    ("14 canal WhatsApp + verificación de Meta", s14_meta_verify),
    ("15 WhatsApp firmado → bot → salida en orden", s15_whatsapp_bot),
    ("16 acuse de lectura de Meta", s16_status_read),
    ("17 ventana de 24 h (Meta 131047)", s17_window),
    ("18 widget publicado: config ETag/CORS + iframe CSP", s18_widget),
    ("19 sesión con clave: origen ajeno 403 + identify", s19_widget_session),
]


def main() -> int:
    failures = 0
    t0 = time.monotonic()
    with backend_server() as base:
        print(f"Backend real en {base}")
        ctx: dict = {}
        for name, fn in SCENARIOS:
            start = time.monotonic()
            try:
                detail = fn(base, ctx)
                print(f"  ✅ {name} ({time.monotonic() - start:.1f}s) — {detail}")
            except (AssertionError, ConnectionClosed, httpx.HTTPError, KeyError, StopIteration) as exc:
                failures += 1
                print(f"  ❌ {name}: {type(exc).__name__}: {exc}")
                if name.startswith("2"):
                    break  # sin login no tiene sentido seguir
        for name in ("ana", "admin"):
            if name in ctx:
                ctx[name].ws.close()
    total = len(SCENARIOS)
    print(f"\nSmoke E2E: {total - failures}/{total} escenarios OK en {time.monotonic() - t0:.1f}s")
    return 1 if failures else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
