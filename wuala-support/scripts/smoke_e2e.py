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
import itertools
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import uuid
from collections.abc import Callable
from pathlib import Path

import httpx
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
PASSWORD = "wuala1234"  # noqa: S105 - credencial de los usuarios DEMO locales
TIMEOUT = 15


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


SCENARIOS = [
    ("1 health/readiness", s1_health),
    ("2 login JWT", s2_login),
    ("3 flujo informativo + CSAT", s3_informative),
    ("4 cancelación automática WU-1235", s4_auto_cancel),
    ("5 corrección con aprobación WU-1234", s5_approval),
    ("6 API caída ERR-1001 → escala", s6_api_down),
    ("7 humano: asignación, nota interna, transferencia, CSAT", s7_human),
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
        if "ana" in ctx:
            ctx["ana"].ws.close()
    total = len(SCENARIOS)
    print(f"\nSmoke E2E: {total - failures}/{total} escenarios OK en {time.monotonic() - t0:.1f}s")
    return 1 if failures else 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
