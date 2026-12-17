"""U1 — contratos (BR-CT-01..07, BR-EX-01..05) con el mock de Wuala."""

import json

import pytest
from django.core.exceptions import ValidationError
from rest_framework.test import APIClient

from apps.accounts.models import Agent
from apps.alerts.models import Alert
from apps.contracts import services
from apps.contracts.engine import BudgetExceeded, ContractEngine
from apps.contracts.models import Contract, ContractValidation
from apps.contracts.schema import input_violations, validate_definition
from apps.conversations.models import Conversation
from apps.integrations import services as integrations
from apps.integrations import tokens
from apps.integrations.models import Correction, InboundRequest, Integration
from apps.integrations.openapi import _cached_spec, get_wuala_client

pytestmark = pytest.mark.django_db
V = ContractValidation


def validate(key, data):
    return services.validate(key, data, origin="console")


def codes(v):
    return [x["code"] for x in v.violations]


# ------------------------------------------------------------------ tabla del FD
@pytest.mark.parametrize(
    ("key", "data", "status", "expected"),
    [
        ("order.cancel", {"order_id": "A1235"}, "valid", []),
        ("order.cancel", {"order_id": "A1234"}, "invalid", ["order.managed_by_wualer"]),
        ("order.cancel", {"order_id": "AD125"}, "invalid", ["order.not_cancellable"]),
        ("order.cancel", {"order_id": "AT125"}, "invalid", ["order.technical_issue"]),
        ("order.cancel", {"order_id": "X125"}, "invalid", ["order.not_found"]),
        ("order.change_slot", {"order_id": "A1235", "slot": "evening"}, "valid", []),
        ("order.change_slot", {"order_id": "A1235", "slot": "morning"}, "invalid", ["slot.unchanged"]),
        ("order.change_slot", {"order_id": "AD125", "slot": "evening"}, "invalid", ["order.not_in_progress"]),
    ],
)
def test_fd_examples(key, data, status, expected):
    v = validate(key, data)
    assert (v.status, codes(v)) == (status, expected)
    assert v.duration_ms >= 0 and v.facts["input"] == data


def test_all_preconditions_are_reported_not_just_the_first():
    v = validate("order.cancel", {"order_id": "ADT124"})  # entregado + técnico + gestionado
    assert codes(v) == ["order.not_cancellable", "order.technical_issue", "order.managed_by_wualer"]


def test_invalid_input_never_calls_wuala(monkeypatch):
    def forbidden(*a, **kw):
        raise AssertionError("no debe llamar a Wuala")

    monkeypatch.setattr(services, "get_wuala_client", forbidden)
    v = validate("order.change_slot", {"order_id": "A1235", "slot": "night"})
    assert v.status == "invalid" and codes(v) == ["input.enum"]
    v = validate("order.cancel", {"order_id": "a b", "extra": 1})
    assert set(codes(v)) == {"input.additionalProperties", "input.pattern"}


def test_upstream_error_saves_error_and_alerts():
    v = validate("order.cancel", {"order_id": "ERR1"})
    assert (v.status, v.error_code) == ("error", "wuala_unavailable")
    alert = Alert.objects.get(kind="contract.error")
    assert alert.source == "contract:order.cancel" and str(v.public_id) in json.dumps(alert.data)


def test_unknown_or_disabled_contract():
    with pytest.raises(services.ContractNotFound):
        validate("order.nope", {})
    Contract.objects.filter(key="order.cancel").update(enabled=False)
    with pytest.raises(services.ContractNotFound):
        validate("order.cancel", {"order_id": "A1235"})


# ------------------------------------------------------------------ presupuesto
class FakeClock:
    def __init__(self, step):
        self.t, self.step = 0.0, step

    def __call__(self):
        self.t += self.step
        return self.t


def test_budget_exceeded_raises_and_lookups_get_bounded_timeout():
    contract = services.get_contract("order.cancel")
    seen = []

    class Client:
        def call(self, op, params, timeout=None):
            seen.append(timeout)
            return {"status": "in_progress"}

    ContractEngine(Client(), budget_s=5, clock=FakeClock(0.5)).evaluate(contract, {"order_id": "A1235"})
    assert all(t is not None and t <= 5 for t in seen)
    with pytest.raises(BudgetExceeded):
        ContractEngine(Client(), budget_s=1, clock=FakeClock(0.6)).evaluate(contract, {"order_id": "A1235"})


def test_budget_exceeded_returns_pending_and_completes_in_queue(monkeypatch, django_capture_on_commit_callbacks):
    real = services._run
    calls = []

    def slow_first(contract, data, *, budget_s):
        calls.append(budget_s)
        if budget_s is not None:
            raise BudgetExceeded
        return real(contract, data, budget_s=None)

    monkeypatch.setattr(services, "_run", slow_first)
    with django_capture_on_commit_callbacks(execute=True):
        v = services.validate("order.cancel", {"order_id": "A1235"}, origin="console", budget_s=5)
        assert v.status == "pending"
    v.refresh_from_db()
    assert v.status == "valid" and calls == [5, None]
    assert services.complete_validation(v.id) is None  # ya no está pendiente


# ------------------------------------------------------------------ ejecución sin aprobación
def test_change_slot_executes_directly_and_is_idempotent(monkeypatch):
    v = services.execute(
        "order.change_slot", {"order_id": "A1235", "slot": "evening"}, idempotency_key="k1", origin="console"
    )
    assert v.execution == "executed" and v.execution_result["response"]["slot"] == "evening"
    again = services.execute(
        "order.change_slot", {"order_id": "A1235", "slot": "evening"}, idempotency_key="k1", origin="console"
    )
    assert again.pk == v.pk and V.objects.count() == 1


def test_invalid_is_never_executed():
    v = services.execute(
        "order.change_slot", {"order_id": "A1235", "slot": "morning"}, idempotency_key="k2", origin="console"
    )
    assert v.status == "invalid" and v.execution == "none"


def test_execution_failure_marks_failed_and_alerts(monkeypatch):
    from apps.integrations.openapi import IntegrationError

    def boom(self, *a, **kw):
        raise IntegrationError("HTTP 422")

    monkeypatch.setattr(ContractEngine, "execute", boom)
    v = services.execute(
        "order.change_slot", {"order_id": "A1235", "slot": "evening"}, idempotency_key="k3", origin="console"
    )
    assert v.execution == "failed" and Alert.objects.filter(kind="contract.execution_failed").exists()


def test_running_execution_is_never_repeated(monkeypatch):
    v = services.validate("order.change_slot", {"order_id": "A1235", "slot": "evening"}, origin="console")
    V.objects.filter(pk=v.pk).update(execution="running", idempotency_key="k4")
    calls = []
    monkeypatch.setattr(ContractEngine, "execute", lambda *a, **kw: calls.append(1))
    again = services.execute("order.change_slot", {}, idempotency_key="k4", origin="console")
    assert again.pk == v.pk and calls == []
    assert services.interrupted(again) is True
    again.refresh_from_db()
    assert again.execution == "failed"
    assert services._execute_now(again).execution == "failed" and calls == []


# ------------------------------------------------------------------ ejecución con aprobación
@pytest.fixture
def supervisor(db):
    from django.contrib.auth import get_user_model

    user = get_user_model().objects.create_user("sup", password="x")
    return Agent.objects.create(user=user, level=3, is_supervisor=True, status=Agent.Status.ONLINE)


def test_cancel_proposes_correction_then_approval_executes(supervisor, django_capture_on_commit_callbacks):
    v = services.execute(
        "order.cancel", {"order_id": "A1235", "reason": "cliente"}, idempotency_key="a1", origin="console"
    )
    assert v.execution == "pending_approval"
    c = Correction.objects.get(pk=v.correction_id)
    assert (c.status, c.operation_id, c.params, c.body) == (
        "proposed",
        "cancelOrder",
        {"orderId": "A1235"},
        {"reason": "cliente"},
    )
    assert c.rule_name == "contract:order.cancel@v1"
    conv = Conversation.objects.get(pk=v.conversation_id)
    assert conv.status == "queued" and conv.required_level == 2 and conv.priority == 2
    assert conv.escalation_reason == "Aprobación requerida: Cancelar pedido"
    with django_capture_on_commit_callbacks(execute=True):
        integrations.approve(c.id, supervisor)
    v.refresh_from_db()
    assert v.execution == "executed"


def test_rejection_updates_validation(supervisor, django_capture_on_commit_callbacks):
    v = services.execute("order.cancel", {"order_id": "A1235"}, idempotency_key="a2", origin="console")
    with django_capture_on_commit_callbacks(execute=True):
        integrations.reject(v.correction_id, supervisor, "no procede")
    v.refresh_from_db()
    assert v.execution == "rejected" and v.execution_result["error"] == "no procede"


def test_hook_ignores_unrelated_corrections(supervisor):
    conv = Conversation.objects.create(customer_id=_customer().id)
    c = Correction.objects.create(conversation=conv, rule_name="regla", operation_id="x", status="executed")
    services.correction_finished(c)  # no lanza ni toca nada
    c.rule_name = "contract:order.cancel@v1"
    services.correction_finished(c)


def _customer():
    from apps.conversations.models import Customer

    return Customer.objects.create(name="C")


# ------------------------------------------------------------------ webhook de punta a punta
@pytest.fixture
def hook():
    integ = Integration.objects.create(name="wuala-core", kind="wuala", signing_secret="s", callback_url="")
    raw = tokens.issue_token(integ, scopes=["hooks:write", "contracts:validate", "contracts:execute"]).token
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {raw}")
    return client


def _send(client, doc, key, capture):
    with capture(execute=True):
        resp = client.post(
            "/api/v1/hooks/inbound/", json.dumps(doc), content_type="application/json", HTTP_IDEMPOTENCY_KEY=key
        )
    return InboundRequest.objects.filter(public_id=resp.json().get("request_id")).first(), resp


def test_webhook_validate_and_contract_scope(hook, django_capture_on_commit_callbacks):
    doc = {"type": "contract.validate", "data": {"contract": "order.cancel", "input": {"order_id": "A1235"}}}
    req, resp = _send(hook, doc, "w1", django_capture_on_commit_callbacks)
    assert resp.status_code == 202
    req.refresh_from_db()
    assert req.status == "done" and req.result["status"] == "valid"
    assert req.result["facts_summary"] == {"order": "found", "grilla": "found"}

    integ = Integration.objects.get()
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens.issue_token(integ, scopes=['hooks:write']).token}")
    resp = client.post(
        "/api/v1/hooks/inbound/", json.dumps(doc), content_type="application/json", HTTP_IDEMPOTENCY_KEY="w2"
    )
    assert resp.status_code == 403 and resp.json()["error"]["code"] == "insufficient_scope"


def test_webhook_unknown_contract_fails_permanently(hook, django_capture_on_commit_callbacks):
    doc = {"type": "contract.validate", "data": {"contract": "order.nope", "input": {}}}
    req, _ = _send(hook, doc, "w3", django_capture_on_commit_callbacks)
    req.refresh_from_db()
    assert (req.status, req.error_code) == ("failed", "contract_not_found")


def test_webhook_execute_with_approval_completes_request_on_approve(
    hook, supervisor, django_capture_on_commit_callbacks
):
    doc = {"type": "contract.execute", "data": {"contract": "order.cancel", "input": {"order_id": "A1235"}}}
    req, _ = _send(hook, doc, "w4", django_capture_on_commit_callbacks)
    req.refresh_from_db()
    assert req.status == "processing" and req.awaiting_approval
    assert req.result["execution"] == "pending_approval"
    v = V.objects.get(inbound_request=req)
    with django_capture_on_commit_callbacks(execute=True):
        integrations.approve(v.correction_id, supervisor)
    req.refresh_from_db()
    assert req.status == "done" and req.result["execution"] == "executed" and not req.awaiting_approval


def test_webhook_execute_direct_and_bad_conversation(hook, django_capture_on_commit_callbacks):
    doc = {
        "type": "contract.execute",
        "data": {"contract": "order.change_slot", "input": {"order_id": "A1235", "slot": "afternoon"}},
    }
    req, _ = _send(hook, doc, "w5", django_capture_on_commit_callbacks)
    req.refresh_from_db()
    assert req.status == "done" and req.result["execution"] == "executed"
    bad = {**doc, "data": {**doc["data"], "conversation_id": 99999}}
    req, _ = _send(hook, bad, "w6", django_capture_on_commit_callbacks)
    req.refresh_from_db()
    assert (req.status, req.error_code) == ("failed", "conversation_not_found")


@pytest.mark.parametrize(
    "data",
    [
        {},
        {"contract": "", "input": {}},
        {"contract": "x", "input": []},
        {"contract": "x", "input": {}, "conversation_id": True},
    ],
)
def test_webhook_contract_data_validation(hook, data):
    resp = hook.post(
        "/api/v1/hooks/inbound/",
        json.dumps({"type": "contract.validate", "data": data}),
        content_type="application/json",
        HTTP_IDEMPOTENCY_KEY="w7",
    )
    assert resp.status_code == 422


# ------------------------------------------------------------------ definición
def _contract(**kw):
    base = dict(Contract.objects.get(key="order.cancel").__dict__)
    base = {k: v for k, v in base.items() if not k.startswith("_") and k not in ("id",)}
    base.update(kw)
    return Contract(**base)


def test_seeded_definitions_are_valid():
    for contract in Contract.objects.all():
        validate_definition(contract, _cached_spec())


@pytest.mark.parametrize(
    ("change", "fragment"),
    [
        ({"key": "Cancel"}, "key"),
        ({"input_schema": {"type": "array"}}, "object"),
        ({"input_schema": {"type": "nope"}}, "input_schema"),
        ({"lookups": [{"name": "order", "operation": "cancelOrder", "params": {}}]}, "GET"),
        ({"lookups": [{"name": "order", "operation": "nada", "params": {}}]}, "inexistente"),
        ({"lookups": [{"operation": "getOrder"}]}, "name"),
        ({"lookups": "x"}, "lookups"),
        ({"preconditions": []}, "preconditions"),
        ({"preconditions": [{"fact": "order", "op": "exists"}]}, "code"),
        ({"preconditions": [{"fact": "order", "op": "zz", "code": "c", "message": "m"}]}, "operador"),
        ({"preconditions": [{"fact": "otro.x", "op": "exists", "code": "c", "message": "m"}]}, "fact"),
        ({"action_operation": "getOrder"}, "GET"),
        ({"action_operation": "noExiste"}, "inexistente"),
        ({"action_body": {"x": "{secreto.valor}"}}, "plantilla"),
    ],
)
def test_invalid_definitions_are_rejected(change, fragment):
    with pytest.raises(ValidationError) as exc:
        validate_definition(_contract(**change), _cached_spec())
    assert fragment in " ".join(exc.value.messages)


def test_input_violations_are_deterministic_and_bounded():
    schema = {"type": "object", "properties": {f"p{i}": {"type": "integer"} for i in range(30)}}
    data = {f"p{i}": "x" for i in range(30)}
    first = input_violations(schema, data)
    assert first == input_violations(schema, data) and len(first) == 20


def test_engine_maps_non_transient_errors(monkeypatch):
    from apps.integrations.openapi import IntegrationError

    class Client:
        def call(self, *a, **kw):
            raise IntegrationError("HTTP 400")

    out = ContractEngine(Client()).evaluate(services.get_contract("order.cancel"), {"order_id": "A1235"})
    assert (out.status, out.error_code) == ("error", "wuala_error")


def test_catalog_lists_enabled_contracts():
    keys = [c["key"] for c in services.catalog()]
    assert keys == ["order.cancel", "order.change_slot"]
    with get_wuala_client() as client:
        assert client.has("cancelOrder")


# ------------------------------------------------------------------ admin
def _form_data(**kw):
    from apps.contracts.admin import ContractForm

    current = Contract.objects.get(key="order.change_slot")
    data = {f: getattr(current, f) for f in ContractForm.Meta.fields}
    data = {k: (json.dumps(v) if isinstance(v, dict | list) else v) for k, v in data.items()}
    data.update(key="order.change_slot_v", **kw)
    return ContractForm(data=data)


def test_admin_form_accepts_valid_and_rejects_invalid_definitions():
    assert _form_data().is_valid()
    form = _form_data(action_operation="getOrder")
    assert not form.is_valid() and "GET" in str(form.errors)


def test_admin_validation_is_read_only(rf):
    from django.contrib.admin.sites import site

    from apps.contracts.admin import ContractValidationAdmin

    assert ContractValidationAdmin(ContractValidation, site).has_add_permission(rf.get("/")) is False


# ------------------------------------------------------------------ retención
def test_purge_validations_in_batches_but_not_pending_ones():
    from datetime import timedelta

    from django.utils import timezone

    from apps.contracts.tasks import purge_contract_data

    old = timezone.now() - timedelta(days=31)
    for i in range(3):
        validate("order.cancel", {"order_id": f"A123{i}"})
    pending = services.execute("order.cancel", {"order_id": "A1235"}, idempotency_key="keep", origin="console")
    recent = validate("order.cancel", {"order_id": "A1239"})
    V.objects.exclude(pk=recent.pk).update(created_at=old)
    assert services.purge(batch=2) == 3
    assert V.objects.filter(purged_at__isnull=False, input={}, facts={}).count() == 3
    pending.refresh_from_db()
    recent.refresh_from_db()
    assert pending.input and recent.input
    assert purge_contract_data() == 0
