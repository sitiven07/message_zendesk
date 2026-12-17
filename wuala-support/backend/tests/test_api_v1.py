"""U1 — API v1: permisos, envelope de errores, cursor, ETag/304, consultas acotadas y OpenAPI."""

import json

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.models import Agent
from apps.contracts import api_v1 as contracts_api
from apps.contracts import services as contract_services
from apps.contracts.engine import BudgetExceeded
from apps.contracts.models import Contract, ContractValidation
from apps.integrations import tokens
from apps.integrations.models import Integration, IntegrationToken

pytestmark = pytest.mark.django_db


def jwt_client(user):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {AccessToken.for_user(user)}")
    return client


def token_client(integration, scopes):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens.issue_token(integration, scopes=scopes).token}")
    return client


@pytest.fixture
def sup(db):
    user = get_user_model().objects.create_user("sup", password="x")
    Agent.objects.create(user=user, level=3, is_supervisor=True)
    return jwt_client(user)


@pytest.fixture
def plain(agent):
    return jwt_client(agent.user)


@pytest.fixture
def integ():
    return Integration.objects.create(name="crm", signing_secret="s")


def err(resp):
    return resp.json()["error"]["code"]


# ------------------------------------------------------------------ integraciones y tokens
def test_supervisor_creates_integration_and_gets_secret_once(sup):
    resp = sup.post("/api/v1/integrations/", {"name": "slack", "kind": "slack"}, format="json")
    assert resp.status_code == 201 and len(resp.json()["signing_secret"]) >= 40
    detail = sup.get(f"/api/v1/integrations/{resp.json()['id']}/").json()
    assert "signing_secret" not in detail
    rotated = sup.post(f"/api/v1/integrations/{resp.json()['id']}/signing-secret").json()["signing_secret"]
    assert rotated != resp.json()["signing_secret"]
    assert Integration.objects.get().signing_secret == rotated


def test_integration_validation_and_patch(sup, integ):
    resp = sup.post("/api/v1/integrations/", {"name": "x", "callback_url": "ftp://a"}, format="json")
    assert (
        resp.status_code == 422 and err(resp) == "invalid_input" and "callback_url" in resp.json()["error"]["details"]
    )
    resp = sup.patch(f"/api/v1/integrations/{integ.id}/", {"is_active": False}, format="json")
    assert resp.status_code == 200 and resp.json()["is_active"] is False


def test_agents_and_tokens_cannot_manage(plain, integ):
    assert err(plain.get("/api/v1/integrations/")) == "forbidden"
    client = token_client(integ, ["hooks:write"])
    assert client.get("/api/v1/integrations/").status_code == 401  # el token no vale fuera de hooks/contratos
    assert APIClient().get("/api/v1/integrations/").status_code == 401


def test_token_lifecycle_through_api(sup, integ):
    resp = sup.post(f"/api/v1/integrations/{integ.id}/tokens/", {"scopes": ["hooks:write"]}, format="json")
    assert resp.status_code == 201
    raw, rec = resp.json()["token"], resp.json()["record"]
    assert raw.startswith("wst_") and rec["token"].endswith("***")
    listing = sup.get(f"/api/v1/integrations/{integ.id}/tokens/").json()
    assert raw not in json.dumps(listing) and listing[0]["active"] is True
    rotated = sup.post(f"/api/v1/integrations/{integ.id}/tokens/{rec['id']}/rotate")
    assert rotated.status_code == 201 and rotated.json()["token"] != raw
    assert IntegrationToken.objects.get(pk=rec["id"]).grace_until is not None
    revoked = sup.post(f"/api/v1/integrations/{integ.id}/tokens/{rec['id']}/revoke").json()
    assert revoked["revoked_at"] and revoked["active"] is False
    again = sup.post(f"/api/v1/integrations/{integ.id}/tokens/{rec['id']}/rotate")
    assert again.status_code == 400 and err(again) == "token_inactive"


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"scopes": []}, "invalid_input"),
        ({"scopes": ["root"]}, "invalid_input"),
        ({"scopes": ["hooks:write"], "expires_at": "2099-01-01T00:00:00Z"}, "invalid_expiry"),
    ],
)
def test_issue_token_errors(sup, integ, body, code):
    resp = sup.post(f"/api/v1/integrations/{integ.id}/tokens/", body, format="json")
    assert err(resp) == code


def test_unknown_resources_are_404_envelopes(sup):
    assert err(sup.get("/api/v1/integrations/999/")) == "not_found"
    assert err(sup.post("/api/v1/integrations/999/tokens/1/revoke")) == "not_found"


def test_cursor_pagination_and_bounded_queries(sup):
    for i in range(7):
        integ = Integration.objects.create(name=f"i{i}", signing_secret="s")
        tokens.issue_token(integ, scopes=["hooks:write"])
    first = sup.get("/api/v1/integrations/?limit=3").json()
    assert len(first["results"]) == 3 and first["next"]
    second = sup.get(first["next"]).json()
    assert {r["name"] for r in first["results"]}.isdisjoint({r["name"] for r in second["results"]})
    assert first["results"][0]["active_tokens"] == 1
    with CaptureQueriesContext(connection) as small:
        sup.get("/api/v1/integrations/?limit=2")
    with CaptureQueriesContext(connection) as large:
        sup.get("/api/v1/integrations/?limit=7")
    assert len(small) == len(large)  # sin N+1


# ------------------------------------------------------------------ operación
def test_ops_metrics_for_agents(plain, integ):
    client = token_client(integ, ["hooks:write"])
    doc = {"type": "alert.raise", "data": {"kind": "k", "severity": "info", "message": "m"}}
    client.post("/api/v1/hooks/inbound/", json.dumps(doc), content_type="application/json", HTTP_IDEMPOTENCY_KEY="m1")
    client.post("/api/v1/hooks/inbound/", json.dumps(doc), content_type="application/json", HTTP_IDEMPOTENCY_KEY="m1")
    client.post("/api/v1/hooks/inbound/", "{}", content_type="application/json", HTTP_IDEMPOTENCY_KEY="m2")
    snap = plain.get("/api/v1/ops/metrics").json()["metrics"]
    assert snap["counters"] == {"ingest.accepted": 1, "ingest.duplicate": 1, "ingest.rejected": 1}
    assert snap["latency_ms"]["ingest"]["count"] == 2 and "ingest_pending" in snap
    assert APIClient().get("/api/v1/ops/metrics").status_code == 401


# ------------------------------------------------------------------ contratos
def test_catalog_etag_and_304(plain):
    resp = plain.get("/api/v1/contracts/")
    assert resp.status_code == 200 and [c["key"] for c in resp.json()["results"]] == [
        "order.cancel",
        "order.change_slot",
    ]
    etag = resp["ETag"]
    again = plain.get("/api/v1/contracts/", HTTP_IF_NONE_MATCH=etag)
    assert again.status_code == 304 and again["ETag"] == etag


def test_catalog_is_cached_without_queries(plain):
    plain.get("/api/v1/contracts/")
    with CaptureQueriesContext(connection) as ctx:
        plain.get("/api/v1/contracts/")
    assert not [q for q in ctx.captured_queries if "contracts_contract" in q["sql"]]


def test_publish_new_version_disables_previous_and_invalidates_catalog(sup, plain):
    etag = plain.get("/api/v1/contracts/")["ETag"]
    current = contracts_api.ContractSerializer(contract_services.get_contract("order.cancel")).data
    definition = {k: v for k, v in current.items() if k not in ("version", "enabled")}
    resp = sup.post("/api/v1/contracts/", {**definition, "title": "Cancelar (v2)"}, format="json")
    assert resp.status_code == 201, resp.json()
    assert resp.json()["version"] == 2
    assert list(Contract.objects.filter(key="order.cancel").values_list("version", "enabled")) == [
        (2, True),
        (1, False),
    ]
    after = plain.get("/api/v1/contracts/", HTTP_IF_NONE_MATCH=etag)
    assert after.status_code == 200 and after["ETag"] != etag


def test_publish_invalid_definition_400_and_agents_forbidden(sup, plain):
    resp = sup.post(
        "/api/v1/contracts/",
        {"key": "x.y", "title": "t", "input_schema": {"type": "object"}, "preconditions": []},
        format="json",
    )
    assert resp.status_code == 400 and err(resp) == "invalid_definition" and resp.json()["error"]["details"]["errors"]
    assert plain.post("/api/v1/contracts/", {}, format="json").status_code == 403


def test_detail_disable_and_404(sup, plain):
    assert plain.get("/api/v1/contracts/order.cancel/").json()["action_operation"] == "cancelOrder"
    assert plain.post("/api/v1/contracts/order.cancel/disable").status_code == 403
    assert sup.post("/api/v1/contracts/order.cancel/disable").status_code == 204
    resp = plain.get("/api/v1/contracts/order.cancel/")
    assert resp.status_code == 404 and err(resp) == "contract_not_found"


def test_validate_via_jwt_and_via_token_with_scope(plain, integ):
    resp = plain.post("/api/v1/contracts/order.cancel/validate", {"input": {"order_id": "A1234"}}, format="json")
    assert resp.status_code == 200 and resp.json()["violations"][0]["code"] == "order.managed_by_wualer"
    assert ContractValidation.objects.get().origin == "console"
    client = token_client(integ, ["contracts:validate"])
    resp = client.post("/api/v1/contracts/order.cancel/validate", {"input": {"order_id": "A1235"}}, format="json")
    assert resp.status_code == 200 and resp.json()["status"] == "valid"
    validation_id = resp.json()["validation_id"]
    assert err(client.get(f"/api/v1/contracts/validations/{validation_id}/")) == "not_found"  # no es de su webhook
    assert plain.get(f"/api/v1/contracts/validations/{validation_id}/").json()["status"] == "valid"
    no_scope = token_client(integ, ["hooks:write"])
    assert (
        err(no_scope.post("/api/v1/contracts/order.cancel/validate", {"input": {}}, format="json"))
        == "insufficient_scope"
    )


def test_validate_bad_body_and_pending(plain, monkeypatch):
    assert err(plain.post("/api/v1/contracts/order.cancel/validate", {"input": [1]}, format="json")) == "invalid_input"
    assert err(plain.post("/api/v1/contracts/nope.x/validate", {"input": {}}, format="json")) == "contract_not_found"

    def slow(*a, **kw):
        raise BudgetExceeded

    monkeypatch.setattr(contract_services, "_run", slow)
    resp = plain.post("/api/v1/contracts/order.cancel/validate", {"input": {"order_id": "A1235"}}, format="json")
    assert resp.status_code == 202 and resp.json()["status"] == "pending"


def test_execute_requires_key_scope_and_is_idempotent(plain, integ):
    url = "/api/v1/contracts/order.change_slot/execute"
    body = {"input": {"order_id": "A1235", "slot": "evening"}}
    assert err(plain.post(url, body, format="json")) == "idempotency_key_required"
    first = plain.post(url, body, format="json", HTTP_IDEMPOTENCY_KEY="e1")
    assert first.status_code == 200 and first.json()["execution"] == "executed"
    again = plain.post(url, body, format="json", HTTP_IDEMPOTENCY_KEY="e1")
    assert again.json()["validation_id"] == first.json()["validation_id"]
    other = plain.post(
        "/api/v1/contracts/order.cancel/execute",
        {"input": {"order_id": "A1235"}},
        format="json",
        HTTP_IDEMPOTENCY_KEY="e1",
    )
    assert other.status_code == 409 and err(other) == "idempotency_conflict"
    validate_only = token_client(integ, ["contracts:validate"])
    assert err(validate_only.post(url, body, format="json", HTTP_IDEMPOTENCY_KEY="e2")) == "insufficient_scope"
    missing = plain.post(url, {**body, "conversation_id": 999}, format="json", HTTP_IDEMPOTENCY_KEY="e3")
    assert err(missing) == "not_found"


# ------------------------------------------------------------------ envelope y OpenAPI
def test_legacy_api_keeps_its_error_format(plain):
    resp = APIClient().get("/api/conversations/")
    assert "detail" in resp.json() and "error" not in resp.json()


def test_v1_405_and_401_use_envelope(plain):
    assert err(plain.delete("/api/v1/ops/metrics")) == "method_not_allowed"
    assert err(APIClient().get("/api/v1/alerts/")) == "not_authenticated"


def test_openapi_schema_only_v1_and_documents_integration_token():
    resp = APIClient().get("/api/schema/?format=json")
    assert resp.status_code == 200
    doc = resp.json()
    assert doc["paths"] and all(p.startswith("/api/v1/") for p in doc["paths"])
    assert "integrationToken" in doc["components"]["securitySchemes"]
    assert "/api/v1/hooks/inbound/" in doc["paths"]
