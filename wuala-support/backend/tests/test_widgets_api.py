"""U2 — widgets: gestión, publicación/rollback, configuración pública, iframe (CSP) y sesión con clave."""

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.models import Agent
from apps.accounts.ws_auth import make_widget_token
from apps.conversations.models import Conversation
from apps.widgets import services
from apps.widgets.models import WidgetConfig, WidgetVersion, new_public_key

WIDGET = "http://localhost:5173"
HOST = "https://www.wuala.com"


def jwt(user):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(user)}")
    return client


@pytest.fixture
def sup(db):
    user = get_user_model().objects.create_user("sup", password="x")
    Agent.objects.create(user=user, level=3, is_supervisor=True)
    return jwt(user)


@pytest.fixture
def published(sup):
    resp = sup.post(
        "/api/v1/widgets/",
        {"name": "Sitio Wuala", "draft": {"allowed_origins": [HOST, "https://*.wuala.co"]}},
        format="json",
    )
    assert resp.status_code == 201, resp.content
    pk = resp.json()["id"]
    assert sup.post(f"/api/v1/widgets/{pk}/publish").status_code == 200
    return WidgetConfig.objects.get(pk=pk)


# ------------------------------------------------------------------ gestión (BR-WG-01/03)
def test_create_validates_and_creates_web_channel(sup):
    resp = sup.post("/api/v1/widgets/", {"name": "W1"}, format="json")
    data = resp.json()
    assert resp.status_code == 201 and data["public_key"].startswith("wk_") and data["version"] == 0
    assert data["snippet"] == f'<script src="{WIDGET}/embed.js" data-widget="{data["public_key"]}" async></script>'
    widget = WidgetConfig.objects.get()
    assert widget.channel.kind == "web" and widget.channel.name == "Widget · W1"
    bad = sup.post("/api/v1/widgets/", {"name": "W2", "draft": {"theme": {"css": "x"}}}, format="json")
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "invalid_config"
    assert "theme" in bad.json()["error"]["details"]


def test_publish_requires_origins_and_keeps_history(sup):
    pk = sup.post("/api/v1/widgets/", {"name": "W1"}, format="json").json()["id"]
    resp = sup.post(f"/api/v1/widgets/{pk}/publish")
    assert resp.status_code == 422 and resp.json()["error"]["code"] == "origins_required"
    draft = {"allowed_origins": [HOST], "texts": {"title": "Ayuda"}}
    assert sup.patch(f"/api/v1/widgets/{pk}/", {"draft": draft}, format="json").status_code == 200
    v1 = sup.post(f"/api/v1/widgets/{pk}/publish").json()
    assert v1["version"] == 1 and v1["published"]["texts"]["title"] == "Ayuda"
    draft["texts"]["title"] = "Soporte 2"
    sup.patch(f"/api/v1/widgets/{pk}/", {"draft": draft}, format="json")
    assert sup.post(f"/api/v1/widgets/{pk}/publish").json()["version"] == 2
    rolled = sup.post(f"/api/v1/widgets/{pk}/rollback", {"version": 1}, format="json").json()
    assert rolled["version"] == 3 and rolled["published"]["texts"]["title"] == "Ayuda"
    versions = sup.get(f"/api/v1/widgets/{pk}/versions").json()["results"]
    assert [v["version"] for v in versions] == [3, 2, 1]
    assert sup.post(f"/api/v1/widgets/{pk}/rollback", {"version": 9}, format="json").status_code == 404
    assert sup.get("/api/v1/widgets/999/versions").status_code == 404


def test_rename_and_deactivate_update_channel(sup, published):
    resp = sup.patch(f"/api/v1/widgets/{published.id}/", {"name": "Nuevo", "is_active": False}, format="json")
    assert resp.status_code == 200
    published.channel.refresh_from_db()
    assert published.channel.name == "Widget · Nuevo" and published.channel.is_active is False
    assert APIClient().get(f"/api/v1/widget/{published.public_key}/config").status_code == 404


def test_management_requires_supervisor(agent, published):
    client = jwt(agent.user)
    assert client.get("/api/v1/widgets/").status_code == 403
    assert client.post(f"/api/v1/widgets/{published.id}/publish").status_code == 403
    assert APIClient().get("/api/v1/widgets/").status_code == 401


# ------------------------------------------------------------------ configuración pública (BR-WG-04)
def test_public_config_only_published_with_etag_and_cors(published, sup):
    url = f"/api/v1/widget/{published.public_key}/config"
    client = APIClient()
    resp = client.get(url, HTTP_ORIGIN=HOST)
    body = resp.json()
    assert resp.status_code == 200 and body["version"] == 1
    assert "allowed_origins" not in resp.content.decode() and "draft" not in body
    assert resp["Access-Control-Allow-Origin"] == HOST and resp["Cache-Control"] == "public, max-age=60"
    assert client.get(url, HTTP_ORIGIN="https://evil.com").get("Access-Control-Allow-Origin") is None
    assert (
        client.get(url, HTTP_ORIGIN="https://tienda.wuala.co")["Access-Control-Allow-Origin"]
        == "https://tienda.wuala.co"
    )
    assert client.get(url, HTTP_IF_NONE_MATCH=resp["ETag"]).status_code == 304
    # el borrador no se ve hasta publicar; al publicar se invalida la caché
    sup.patch(
        f"/api/v1/widgets/{published.id}/",
        {"draft": {"allowed_origins": [HOST], "texts": {"title": "Nuevo"}}},
        format="json",
    )
    assert client.get(url).json()["texts"]["title"] == "Soporte Wuala"
    sup.post(f"/api/v1/widgets/{published.id}/publish")
    assert client.get(url).json()["texts"]["title"] == "Nuevo"


def test_public_config_not_found_cases(sup):
    client = APIClient()
    assert client.get("/api/v1/widget/wk_noexiste/config").json()["error"]["code"] == "widget_not_found"
    assert client.get("/api/v1/widget/sin-prefijo/config").status_code == 404
    pk = sup.post("/api/v1/widgets/", {"name": "Borrador"}, format="json").json()["id"]
    key = WidgetConfig.objects.get(pk=pk).public_key
    assert client.get(f"/api/v1/widget/{key}/config").status_code == 404  # nunca publicado


# ------------------------------------------------------------------ iframe (BR-WG-05)
def test_frame_csp_frame_ancestors(published):
    resp = APIClient().get(f"/embed/frame/{published.public_key}/")
    csp = resp["Content-Security-Policy"]
    assert resp.status_code == 200 and f"frame-ancestors {HOST} https://*.wuala.co" in csp
    assert "X-Frame-Options" not in resp and "'unsafe-eval'" not in csp
    html = resp.content.decode()
    assert 'id="ws-embed-config"' in html and "/assets/widget-embed.js" in html
    nonce = csp.split("'nonce-")[1].split("'")[0]
    assert f'nonce="{nonce}"' in html
    preview = APIClient().get(f"/embed/frame/{published.public_key}/?preview=1")
    assert "http://localhost:5174" in preview["Content-Security-Policy"]


def test_frame_not_found_and_dev_mode(published, settings):
    missing = APIClient().get("/embed/frame/wk_noexiste/")
    assert missing.status_code == 404 and "frame-ancestors 'none'" in missing["Content-Security-Policy"]
    settings.WIDGET_DEV_SERVER = True
    dev = APIClient().get(f"/embed/frame/{published.public_key}/")
    assert "/src/embed-main.tsx" in dev.content.decode() and "'unsafe-inline'" in dev["Content-Security-Policy"]


def test_frame_ancestors_helper():
    assert services.frame_ancestors(None) == "frame-ancestors 'none'"
    assert services.frame_ancestors({"origins": []}, preview=True).endswith("http://localhost:5174")


# ------------------------------------------------------------------ sesión con clave (BR-WG-06/07)
def session(body, origin=WIDGET):
    return APIClient().post("/api/widget/session/", body, format="json", HTTP_ORIGIN=origin)


def test_session_with_key_tags_conversation(seeded, published):
    resp = session({"name": "Laura", "widget_key": published.public_key, "host_origin": HOST})
    assert resp.status_code == 201, resp.content
    conv = Conversation.objects.get(pk=resp.json()["conversation_id"])
    assert conv.channel_id == published.channel_id
    assert conv.context == {"origin": HOST, "widget_key": published.public_key}
    sub = session({"name": "Ana", "widget_key": published.public_key, "host_origin": "https://shop.wuala.co"})
    assert sub.status_code == 201


@pytest.mark.parametrize(
    ("host", "origin"),
    [("https://evil.com", WIDGET), (HOST, "https://evil.com"), ("", WIDGET), (HOST, "")],
)
def test_session_with_key_rejects_foreign_origins(seeded, published, host, origin):
    resp = session({"name": "X", "widget_key": published.public_key, "host_origin": host}, origin=origin)
    assert resp.status_code == 403 and resp.json()["code"] == "origin_not_allowed"
    assert not Conversation.objects.exists()


def test_session_with_unknown_key_and_legacy_without_key(seeded, published):
    assert session({"name": "X", "widget_key": "wk_nada", "host_origin": HOST}).status_code == 404
    legacy = session({"name": "Pedro"}, origin="https://cualquiera.com")
    assert legacy.status_code == 201  # P10: sin clave, idéntico a antes
    assert Conversation.objects.get().channel_id is None


def test_identify_updates_customer_unverified(seeded, published):
    resp = session({"name": "Visitante", "widget_key": published.public_key, "host_origin": HOST})
    token = resp.json()["token"]
    client = APIClient()
    ok = client.patch("/api/widget/customer/", {"token": token, "name": "Laura", "email": "l@x.co"}, format="json")
    assert ok.status_code == 200 and ok.json() == {"name": "Laura", "verified": False}
    conv = Conversation.objects.get()
    assert conv.customer.email == "l@x.co" and conv.context["identity_verified"] is False
    bad = client.patch("/api/widget/customer/", {"token": "falso", "name": "X"}, format="json")
    assert bad.status_code == 403
    invalid = client.patch("/api/widget/customer/", {"token": token, "email": "no-es-email"}, format="json")
    assert invalid.status_code == 400
    Conversation.objects.update(status="closed")
    closed = client.patch("/api/widget/customer/", {"token": make_widget_token(conv.id), "name": "Y"}, format="json")
    assert closed.status_code == 403


def test_widget_origin_ok_and_lookup_cache(published, settings):
    assert services.widget_origin_ok(WIDGET)
    assert services.widget_origin_ok("http://127.0.0.1:5173")  # local: orígenes CORS de desarrollo
    assert not services.widget_origin_ok("")
    settings.IS_LOCAL = False
    assert not services.widget_origin_ok("http://127.0.0.1:5173")
    cache.clear()
    assert services.lookup("wk_" + "x" * 30) is None
    assert services.lookup(published.public_key)["version"] == 1


def test_models_helpers(published):
    assert new_public_key().startswith("wk_") and len(new_public_key()) == 19
    assert published.is_published and str(published).startswith("Sitio Wuala")
    assert str(WidgetVersion.objects.get()) == f"{published.id} v1"


def test_admin_pages_render_without_secrets(published, client, monkeypatch):
    from apps.omnichannel.models import Channel

    monkeypatch.setenv("WA_TOKEN_ADM", "valor-secreto")
    Channel.objects.create(
        kind="whatsapp",
        name="WA",
        external_id="PN1",
        token_env="WA_TOKEN_ADM",
        app_secret_env="X_SECRET",
        verify_token_env="X_VERIFY",
    )
    admin = get_user_model().objects.create_superuser("root", "r@x.co", "x")
    client.force_login(admin)
    for url in (
        "/admin/omnichannel/channel/",
        "/admin/omnichannel/channelinbound/",
        "/admin/omnichannel/outbounddelivery/",
        "/admin/widgets/widgetconfig/",
        f"/admin/widgets/widgetconfig/{published.id}/change/",
    ):
        resp = client.get(url)
        assert resp.status_code == 200, url
        assert "valor-secreto" not in resp.content.decode()
    assert "token_env: sí" in client.get("/admin/omnichannel/channel/").content.decode()
    assert client.get("/admin/omnichannel/channelinbound/add/").status_code == 403
    assert client.get("/admin/widgets/widgetconfig/add/").status_code == 403
