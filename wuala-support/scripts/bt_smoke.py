#!/usr/bin/env python3
"""
BT-SMOKE: smoke HTTP/WS de la superficie visible de un stack YA levantado.

Verifica cada URL pública o anunciada (status + contenido mínimo) y, con `--worker`,
el recorrido de la plataforma de integración a través del worker real (sin modo eager):
webhook → cola `ingest` → `done`, y callback → cola `callbacks` → bloqueo SSRF + alerta.

    python scripts/bt_smoke.py                                   # stack de compose (localhost)
    python scripts/bt_smoke.py --api http://127.0.0.1:8000 --no-worker

Sale con 0 si todo pasa. Usa los usuarios DEMO locales (nunca contra producción).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import uuid
from collections.abc import Callable

import httpx
from websockets.sync.client import connect

PASSWORD = "wuala1234"  # noqa: S105 - credencial de los usuarios DEMO locales
TIMEOUT = 10
results: list[tuple[bool, str, str]] = []


def check(name: str, fn: Callable[[], str]) -> None:
    try:
        detail = fn()
        results.append((True, name, detail))
        print(f"  ✅ {name} — {detail}")
    except Exception as exc:  # noqa: BLE001 - se informa cada fallo y se sigue
        results.append((False, name, f"{type(exc).__name__}: {exc}"))
        print(f"  ❌ {name}: {type(exc).__name__}: {exc}")


def expect(resp: httpx.Response, status: int, needle: str | None = None) -> str:
    assert resp.status_code == status, f"HTTP {resp.status_code} (esperado {status}): {resp.text[:200]}"
    if needle is not None:
        assert needle in resp.text, f"falta «{needle}» en la respuesta"
    return f"{status}" + (f" · «{needle}»" if needle else "")


def spa(base: str) -> str:
    resp = httpx.get(f"{base}/", timeout=TIMEOUT)
    expect(resp, 200, '<div id="root">')
    bundle = re.search(r'src="(/assets/[^"]+\.js)"', resp.text)
    if bundle is None:  # servidor de desarrollo de Vite: módulo de entrada en vez de bundle
        entry = re.search(r'src="(/src/[^"]+\.tsx?)"', resp.text)
        assert entry, "sin bundle JS ni módulo de entrada en index.html"
        mod = httpx.get(f"{base}{entry[1]}", timeout=TIMEOUT)
        assert mod.status_code == 200 and "import" in mod.text, f"módulo {entry[1]}: {mod.status_code}"
        return f"200 · #root · módulo {entry[1]} (Vite dev)"
    js = httpx.get(f"{base}{bundle[1]}", timeout=TIMEOUT)
    assert js.status_code == 200 and len(js.content) > 10_000, f"bundle {js.status_code}"
    csp = resp.headers.get("content-security-policy", "")
    extra = " · CSP" if "default-src 'self'" in csp else " · sin CSP (vite preview)"
    return f"200 · #root · bundle {len(js.content) // 1024} kB{extra}"


def ws_hello(url: str, origin: str) -> str:
    with connect(url, origin=origin, open_timeout=TIMEOUT) as conn:
        msg = json.loads(conn.recv(timeout=TIMEOUT))
        assert msg["type"] == "hello", msg
    return "hello"


def jwt(api: str, user: str) -> str:
    resp = httpx.post(f"{api}/api/auth/token/", json={"username": user, "password": PASSWORD}, timeout=TIMEOUT)
    assert resp.status_code == 200, f"login {user}: {resp.status_code}"
    return resp.json()["access"]


def poll(client: httpx.Client, url: str, done: Callable[[dict], bool], timeout: float = 30) -> dict:
    deadline = time.monotonic() + timeout
    while True:
        data = client.get(url).json()
        if done(data) or time.monotonic() > deadline:
            return data
        time.sleep(0.3)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--widget", default="http://localhost:5173")
    ap.add_argument("--panel", default="http://localhost:5174")
    ap.add_argument("--rabbit", default="http://localhost:15672", help="UI de RabbitMQ anunciada por compose; '' omite")
    ap.add_argument("--no-worker", dest="worker", action="store_false", help="omite el recorrido por el worker real")
    args = ap.parse_args()
    api, widget, panel = args.api, args.widget, args.panel
    print(f"BT-SMOKE contra api={api} widget={widget} panel={panel}")

    # ------------------------------------------------------------ backend: superficie pública
    check("GET /health/", lambda: expect(httpx.get(f"{api}/health/", timeout=TIMEOUT), 200, "ok"))
    check(
        "GET /api/health/ready/", lambda: expect(httpx.get(f"{api}/api/health/ready/", timeout=TIMEOUT), 200, "ready")
    )
    check(
        "GET /admin/login/",
        lambda: expect(httpx.get(f"{api}/admin/login/", timeout=TIMEOUT), 200, "csrfmiddlewaretoken"),
    )
    check("GET /api/docs/ (Swagger)", lambda: expect(httpx.get(f"{api}/api/docs/", timeout=TIMEOUT), 200, "swagger"))
    check(
        "GET /api/schema/ (OpenAPI v1)",
        lambda: expect(httpx.get(f"{api}/api/schema/", timeout=TIMEOUT), 200, "/api/v1/hooks/inbound/"),
    )
    check(
        "GET /api/conversations/ sin token → 401 (API legada)",
        lambda: expect(httpx.get(f"{api}/api/conversations/", timeout=TIMEOUT), 401, '"detail"'),
    )
    check(
        "GET /api/v1/alerts/ sin token → 401 envelope",
        lambda: expect(httpx.get(f"{api}/api/v1/alerts/", timeout=TIMEOUT), 401, '"not_authenticated"'),
    )

    def bad_token() -> str:
        resp = httpx.post(
            f"{api}/api/v1/hooks/inbound/",
            json={},
            headers={"Authorization": "Bearer wst_aaaaaaaa_x"},
            timeout=TIMEOUT,
        )
        out = expect(resp, 401, '"invalid_token"')
        assert resp.headers.get("www-authenticate", "").startswith("Bearer"), "sin WWW-Authenticate"
        return out + " · WWW-Authenticate"

    check("POST /api/v1/hooks/inbound/ token inválido → 401", bad_token)

    def widget_session() -> str:
        resp = httpx.post(f"{api}/api/widget/session/", json={"name": "BT smoke"}, timeout=TIMEOUT)
        out = expect(resp, 201, '"token"')
        ws_base = widget.replace("http", "ws", 1)
        ws_hello(f"{ws_base}/ws/chat/?token={resp.json()['token']}", widget)
        return out + " · WS :widget/ws/chat/ hello (proxy)"

    check("POST /api/widget/session/ + WS cliente", widget_session)

    # ------------------------------------------------------------ SPA y proxies
    check("GET widget /", lambda: spa(widget))
    check("GET panel /", lambda: spa(panel))
    check(
        "GET widget /api/health/ready/ (proxy)",
        lambda: expect(httpx.get(f"{widget}/api/health/ready/", timeout=TIMEOUT), 200, "ready"),
    )
    check(
        "GET panel /api/health/ready/ (proxy)",
        lambda: expect(httpx.get(f"{panel}/api/health/ready/", timeout=TIMEOUT), 200, "ready"),
    )
    ana = jwt(api, "ana")
    check(
        "GET panel /api/v1/ops/metrics (proxy, JWT)",
        lambda: expect(
            httpx.get(f"{panel}/api/v1/ops/metrics", headers={"Authorization": f"Bearer {ana}"}, timeout=TIMEOUT),
            200,
            "window_minutes",
        ),
    )
    check(
        "WS panel /ws/agent/ (proxy, JWT)",
        lambda: ws_hello(f"{panel.replace('http', 'ws', 1)}/ws/agent/?token={ana}", panel),
    )

    def catalog_etag() -> str:
        headers = {"Authorization": f"Bearer {ana}"}
        first = httpx.get(f"{api}/api/v1/contracts/", headers=headers, timeout=TIMEOUT)
        expect(first, 200, "order.cancel")
        again = httpx.get(f"{api}/api/v1/contracts/", headers={**headers, "If-None-Match": first.headers["etag"]})
        assert again.status_code == 304, again.status_code
        return "200 · order.cancel · ETag → 304"

    check("GET /api/v1/contracts/ (caché + ETag)", catalog_etag)

    # ------------------------------------------------------------ U2: widget instalable (iframe)
    check(
        "GET widget /embed.js (loader)",
        lambda: expect(httpx.get(f"{widget}/embed.js", timeout=TIMEOUT), 200, "WualaSupport"),
    )
    embed: dict = {}

    def widget_publish() -> str:
        sup = {"Authorization": f"Bearer {jwt(api, 'admin')}"}
        draft = {"allowed_origins": ["https://bt-smoke.example"]}
        resp = httpx.post(
            f"{api}/api/v1/widgets/", json={"name": "BT smoke", "draft": draft}, headers=sup, timeout=TIMEOUT
        )
        expect(resp, 201, "wk_")
        pub = httpx.post(f"{api}/api/v1/widgets/{resp.json()['id']}/publish", headers=sup, timeout=TIMEOUT)
        expect(pub, 200, '"version"')
        embed["key"] = resp.json()["public_key"]
        return f"widget {embed['key'][:7]}… publicado v{pub.json()['version']}"

    check("POST /api/v1/widgets/ + publish (supervisor)", widget_publish)

    def public_config() -> str:
        url = f"{api}/api/v1/widget/{embed['key']}/config"
        first = httpx.get(url, timeout=TIMEOUT)
        expect(first, 200, '"on_primary"')
        assert "allowed_origins" not in first.text, "la configuración pública expone orígenes"
        again = httpx.get(url, headers={"If-None-Match": first.headers["etag"]}, timeout=TIMEOUT)
        assert again.status_code == 304, again.status_code
        return "200 · sin orígenes · ETag → 304"

    check("GET /api/v1/widget/{key}/config (pública)", public_config)

    def frame() -> str:
        resp = httpx.get(f"{widget}/embed/frame/{embed['key']}/", timeout=TIMEOUT)
        expect(resp, 200, "ws-embed-config")
        csp = resp.headers.get_list("content-security-policy")
        assert len(csp) == 1, f"se esperaba una sola CSP, hay {len(csp)}"
        assert "frame-ancestors https://bt-smoke.example" in csp[0], csp[0]
        return "200 · CSP única con frame-ancestors del origen publicado"

    check("GET widget /embed/frame/{key}/ (proxy, CSP)", frame)

    if args.rabbit:
        check(
            "GET RabbitMQ UI (anunciada por compose)",
            lambda: expect(httpx.get(f"{args.rabbit}/", timeout=TIMEOUT), 200, "RabbitMQ"),
        )

    # ------------------------------------------------------------ plataforma por el worker real
    if args.worker:
        admin = httpx.Client(base_url=api, headers={"Authorization": f"Bearer {jwt(api, 'admin')}"}, timeout=TIMEOUT)
        name = f"bt-smoke-{uuid.uuid4().hex[:6]}"
        state: dict = {}

        def integration() -> str:
            resp = admin.post("/api/v1/integrations/", json={"name": name, "kind": "generic"})
            expect(resp, 201, "signing_secret")
            scopes = ["hooks:write", "requests:read", "contracts:validate"]
            tok = admin.post(f"/api/v1/integrations/{resp.json()['id']}/tokens/", json={"scopes": scopes})
            expect(tok, 201, "wst_")
            state["hook"] = httpx.Client(
                base_url=api, headers={"Authorization": f"Bearer {tok.json()['token']}"}, timeout=TIMEOUT
            )
            return f"integración {resp.json()['id']} + token {tok.json()['record']['token']}"

        check("POST /api/v1/integrations/ + token (supervisor)", integration)

        def through_worker(doc: dict, done: Callable[[dict], bool]) -> dict:
            hook: httpx.Client = state["hook"]
            resp = hook.post("/api/v1/hooks/inbound/", json=doc, headers={"Idempotency-Key": uuid.uuid4().hex})
            expect(resp, 202, '"request_id"')
            return poll(hook, resp.json()["status_url"], done)

        def validate() -> str:
            doc = {"type": "contract.validate", "data": {"contract": "order.cancel", "input": {"order_id": "A1235"}}}
            st = through_worker(doc, lambda d: d["status"] in ("done", "failed"))
            assert st["status"] == "done" and st["result"]["status"] == "valid", st
            return "202 → worker (cola ingest) → done/valid"

        check("webhook contract.validate por el worker", validate)

        def open_case() -> str:
            doc = {"type": "conversation.open", "data": {"customer": {"name": "BT"}, "message": "Hola desde BT"}}
            st = through_worker(doc, lambda d: d["status"] in ("done", "failed"))
            assert st["status"] == "done" and st["result"]["conversation_id"], st
            return f"done · caso {st['result']['conversation_id']} en cola humana"

        check("webhook conversation.open por el worker", open_case)

        def callback_ssrf() -> str:
            doc = {
                "type": "alert.raise",
                "data": {"kind": "bt", "severity": "info", "message": "BT smoke"},
                "callback_url": "http://127.0.0.1:9/cb",
            }
            st = through_worker(doc, lambda d: d["callback_status"] in ("delivered", "exhausted"))
            assert st["status"] == "done" and st["callback_status"] == "exhausted", st
            alerts = admin.get("/api/v1/alerts/", params={"status": "open"}).json()["results"]
            assert any(a["kind"] == "callback.exhausted" for a in alerts), "sin alerta callback.exhausted"
            return "callback a loopback bloqueado (SSRF) → exhausted + alerta callback.exhausted (cola callbacks)"

        check("callback por el worker con defensa SSRF", callback_ssrf)

    ok = sum(1 for passed, _, _ in results if passed)
    print(f"\nBT-SMOKE: {ok}/{len(results)} verificaciones OK")
    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
