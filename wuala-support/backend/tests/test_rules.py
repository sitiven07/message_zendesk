from apps.integrations.mock_transport import mock_transport
from apps.integrations.openapi import NotFound, OpenAPIClient, load_spec
from apps.integrations.rules import condition_ok, render

FACTS = {"order_id": "WU-1", "slot": "evening", "order": {"status": "in_progress", "slot": "morning"}, "grilla": None}


def test_render_keeps_types_and_formats():
    assert render({"a": "{order_id}", "b": "Pedido {order_id} en {order.status}"}, FACTS) == {
        "a": "WU-1",
        "b": "Pedido WU-1 en in_progress",
    }
    assert render("{order}", FACTS) == FACTS["order"]


def test_conditions():
    assert condition_ok({"fact": "grilla", "op": "missing"}, FACTS)
    assert condition_ok({"fact": "order.status", "op": "in", "value": ["in_progress"]}, FACTS)
    assert not condition_ok({"fact": "order.slot", "op": "eq", "value": "{slot}"}, FACTS)
    assert not condition_ok({"fact": "order.nope", "op": "gt", "value": 3}, FACTS)


def test_openapi_client_against_mock(settings):
    client = OpenAPIClient(load_spec(), base_url="http://wuala.mock/v1", transport=mock_transport())
    assert {"getOrder", "cancelOrder", "changeOrderSlot", "updateOrderStatus"} <= set(client.operations)
    assert client.call("getOrder", {"orderId": "WU-12"})["id"] == "WU-12"
    try:
        client.call("getOrder", {"orderId": "X1"})
        raise AssertionError
    except NotFound:
        pass
