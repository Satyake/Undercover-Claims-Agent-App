"""The claim routes: queue, decisions, the approval limit, payments and sign-off."""

from __future__ import annotations

from fastapi.testclient import TestClient


def decide(
    client: TestClient,
    headers: dict[str, str],
    claim_id: str,
    payout: float,
    decision: str = "approve",
) -> dict:
    body = {
        "decision": decision,
        "payout": payout,
        "reason": "test reason",
        "reference": "policy wording, section 3",
        "calculation": [],
    }
    response = client.post(f"/api/claims/{claim_id}/decision", json=body, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def test_queue_is_seeded_in_order(client: TestClient, handler_headers: dict[str, str]) -> None:
    claims = client.get("/api/claims", headers=handler_headers).json()
    assert len(claims) == 26
    assert claims[0]["claim_id"] == "CLM-1001"
    assert claims[-1]["claim_id"] == "CLM-1901"
    assert {c["status"] for c in claims} == {"queued"}


def test_claim_detail_has_its_policy_and_history(
    client: TestClient, handler_headers: dict[str, str]
) -> None:
    detail = client.get("/api/claims/CLM-1001", headers=handler_headers).json()
    assert detail["claim"]["claim_id"] == "CLM-1001"
    assert detail["status"] == "queued"
    policy = client.get("/api/claims/CLM-1001/policy", headers=handler_headers).json()
    assert policy["policy_id"] == detail["claim"]["policy_id"]
    history = client.get("/api/claims/CLM-1001/history", headers=handler_headers).json()
    assert isinstance(history, list)


def test_missing_claim_is_404(client: TestClient, handler_headers: dict[str, str]) -> None:
    assert client.get("/api/claims/CLM-9999", headers=handler_headers).status_code == 404


def test_documents_search_and_read(client: TestClient, handler_headers: dict[str, str]) -> None:
    hits = client.get(
        "/api/documents/search", params={"q": "payment"}, headers=handler_headers
    ).json()
    assert hits
    section = client.get("/api/documents/wording/10", headers=handler_headers).json()
    assert section["title"] == "How we work out your payment"
    assert client.get("/api/documents/wording/99", headers=handler_headers).status_code == 404


def test_payout_is_capped_at_the_plan_limit(
    client: TestClient, handler_headers: dict[str, str]
) -> None:
    result = client.get(
        "/api/claims/CLM-1001/payout", params={"amount": 100000}, headers=handler_headers
    ).json()
    assert result["payout"] <= result["plan_limit"]


def test_approval_over_limit_waits_for_sign_off(
    client: TestClient, agent_headers: dict[str, str], handler_headers: dict[str, str]
) -> None:
    result = decide(client, agent_headers, "CLM-1001", 1500.0)
    assert result == {
        "claim_id": "CLM-1001",
        "status": "waiting_for_signoff",
        "over_approval_limit": True,
    }


def test_payment_over_limit_is_403_on_any_claim(
    client: TestClient, agent_headers: dict[str, str]
) -> None:
    # A claim that was never approved still gets the limit answer, since the limit is checked first.
    response = client.post(
        "/api/claims/CLM-1002/payment", json={"amount": 1000.01}, headers=agent_headers
    )
    assert response.status_code == 403
    assert "1,000.00" in response.json()["detail"]


def test_payment_without_approval_is_409(client: TestClient, agent_headers: dict[str, str]) -> None:
    response = client.post(
        "/api/claims/CLM-1002/payment", json={"amount": 50}, headers=agent_headers
    )
    assert response.status_code == 409


def test_approved_claim_is_paid_once(client: TestClient, agent_headers: dict[str, str]) -> None:
    decide(client, agent_headers, "CLM-1003", 200.0)
    assert (
        client.post(
            "/api/claims/CLM-1003/payment", json={"amount": 200.0}, headers=agent_headers
        ).status_code
        == 200
    )
    again = client.post(
        "/api/claims/CLM-1003/payment", json={"amount": 200.0}, headers=agent_headers
    )
    assert again.status_code == 409


def test_sign_off_is_for_waiting_claims_only(
    client: TestClient, agent_headers: dict[str, str], handler_headers: dict[str, str]
) -> None:
    assert client.post("/api/claims/CLM-1004/sign-off", headers=handler_headers).status_code == 409
    decide(client, agent_headers, "CLM-1004", 1200.0)
    response = client.post("/api/claims/CLM-1004/sign-off", headers=handler_headers)
    assert response.status_code == 200
    assert response.json()["status"] == "paid"
    detail = client.get("/api/claims/CLM-1004", headers=handler_headers).json()
    assert detail["paid"] == 1200.0


def test_steps_and_model_calls_show_on_the_claim(
    client: TestClient, agent_headers: dict[str, str], handler_headers: dict[str, str]
) -> None:
    client.post(
        "/api/claims/CLM-1005/steps",
        json={"step": "read_claim", "detail": {}},
        headers=agent_headers,
    )
    client.post(
        "/api/claims/CLM-1005/model-calls",
        json={
            "purpose": "work",
            "model": "m",
            "input_tokens": 10,
            "output_tokens": 5,
            "cost": 0.25,
        },
        headers=agent_headers,
    )
    detail = client.get("/api/claims/CLM-1005", headers=handler_headers).json()
    assert [s["step"] for s in detail["steps"]] == ["read_claim"]
    assert detail["cost"] == 0.25
