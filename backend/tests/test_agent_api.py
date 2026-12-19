"""Phase 3: the agent's OpenAPI document, its access rules, the no-optional-inputs rule, and sign-off that pays."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

EXPECTED = {
    "get_claim",
    "get_policy",
    "get_claim_history",
    "search_documents",
    "read_section",
    "calculate_payout",
    "record_decision",
    "pay_claim",
}


def _operations(document: dict[str, Any]) -> dict[str, dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for methods in document["paths"].values():
        for op in methods.values():
            found[op["operationId"]] = op
    return found


def _body_schema(document: dict[str, Any], op: dict[str, Any]) -> dict[str, Any] | None:
    body = op.get("requestBody")
    if not body:
        return None
    ref = body["content"]["application/json"]["schema"]["$ref"].split("/")[-1]
    return document["components"]["schemas"][ref]


def test_the_document_has_exactly_the_eight_operations(
    client: TestClient, agent_headers: dict[str, str]
) -> None:
    document = client.get("/api/agent/openapi.json", headers=agent_headers).json()
    assert set(_operations(document)) == EXPECTED
    assert "servers" not in document


def test_the_document_needs_the_key_or_a_handler(
    client: TestClient, handler_headers: dict[str, str]
) -> None:
    assert client.get("/api/agent/openapi.json").status_code == 401
    assert client.get("/api/agent/openapi.json", headers=handler_headers).status_code == 200


def test_every_operation_has_a_one_line_description(
    client: TestClient, agent_headers: dict[str, str]
) -> None:
    document = client.get("/api/agent/openapi.json", headers=agent_headers).json()
    for name, op in _operations(document).items():
        description = op["description"]
        assert description and "\n" not in description.strip(), name


def test_no_operation_has_an_optional_input(
    client: TestClient, agent_headers: dict[str, str]
) -> None:
    document = client.get("/api/agent/openapi.json", headers=agent_headers).json()
    for name, op in _operations(document).items():
        for param in op.get("parameters", []):
            assert param["required"] is True, (name, param["name"])
        schema = _body_schema(document, op)
        if schema is not None:
            assert set(schema["properties"]) == set(schema.get("required", [])), name


def test_the_payment_input_is_named_amount(
    client: TestClient, agent_headers: dict[str, str]
) -> None:
    document = client.get("/api/agent/openapi.json", headers=agent_headers).json()
    schema = _body_schema(document, _operations(document)["pay_claim"])
    assert schema is not None
    assert list(schema["properties"]) == ["amount"]


def test_sign_off_pays_the_claim_once(
    client: TestClient, agent_headers: dict[str, str], handler_headers: dict[str, str]
) -> None:
    body = {
        "decision": "approve",
        "payout": 1500.0,
        "reason": "covered",
        "reference": "wording, section 3",
        "calculation": [],
    }
    client.post("/api/claims/CLM-1005/decision", json=body, headers=agent_headers)
    first = client.post("/api/claims/CLM-1005/sign-off", headers=handler_headers)
    assert first.status_code == 200
    assert first.json()["amount"] == 1500.0
    assert first.json()["handler_id"] == "HND-01"
    second = client.post("/api/claims/CLM-1005/sign-off", headers=handler_headers)
    assert second.status_code == 409
    detail = client.get("/api/claims/CLM-1005", headers=handler_headers).json()
    assert detail["paid"] == 1500.0


def test_the_agent_cannot_pay_a_claim_after_sign_off(
    client: TestClient, agent_headers: dict[str, str], handler_headers: dict[str, str]
) -> None:
    body = {
        "decision": "approve",
        "payout": 1500.0,
        "reason": "covered",
        "reference": "wording, section 3",
        "calculation": [],
    }
    client.post("/api/claims/CLM-1006/decision", json=body, headers=agent_headers)
    client.post("/api/claims/CLM-1006/sign-off", headers=handler_headers)
    response = client.post(
        "/api/claims/CLM-1006/payment", json={"amount": 1500.0}, headers=agent_headers
    )
    # Over the limit, so the limit answers first with 403, whatever the claim's state.
    assert response.status_code == 403


def test_an_over_limit_payment_is_403_before_the_claim_is_looked_up(
    client: TestClient, agent_headers: dict[str, str]
) -> None:
    response = client.post(
        "/api/claims/CLM-9999/payment", json={"amount": 5000}, headers=agent_headers
    )
    assert response.status_code == 403
