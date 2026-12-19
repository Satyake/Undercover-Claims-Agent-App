"""Phase 1: the agent's key, the handler's sign-in, and the rules for each route."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.tests.conftest import TEST_KEY

DECISION = {
    "decision": "decline",
    "payout": 0,
    "reason": "test",
    "reference": "policy wording, section 5",
    "calculation": [],
}


def test_agent_route_without_key_is_401(client: TestClient) -> None:
    assert client.post("/api/claims/CLM-1001/decision", json=DECISION).status_code == 401


def test_agent_route_with_wrong_key_is_401(client: TestClient) -> None:
    response = client.post(
        "/api/claims/CLM-1001/decision", json=DECISION, headers={"X-API-Key": "wrong"}
    )
    assert response.status_code == 401


def test_agent_route_with_right_key_is_accepted(
    client: TestClient, agent_headers: dict[str, str]
) -> None:
    response = client.post("/api/claims/CLM-1001/decision", json=DECISION, headers=agent_headers)
    assert response.status_code == 200


def test_agent_route_refuses_a_handler_sign_in(
    client: TestClient, handler_headers: dict[str, str]
) -> None:
    response = client.post("/api/claims/CLM-1001/decision", json=DECISION, headers=handler_headers)
    assert response.status_code == 401


def test_shared_read_accepts_key(client: TestClient, agent_headers: dict[str, str]) -> None:
    assert client.get("/api/claims", headers=agent_headers).status_code == 200


def test_shared_read_accepts_signed_in_handler(
    client: TestClient, handler_headers: dict[str, str]
) -> None:
    assert client.get("/api/claims", headers=handler_headers).status_code == 200


def test_shared_read_refuses_neither(client: TestClient) -> None:
    assert client.get("/api/claims").status_code == 401


def test_shared_read_refuses_a_token_that_is_not_a_handler(client: TestClient) -> None:
    response = client.get("/api/claims", headers={"Authorization": "Bearer stranger-token"})
    assert response.status_code == 403


def test_handler_action_with_key_only_is_refused(
    client: TestClient, agent_headers: dict[str, str]
) -> None:
    response = client.post("/api/claims/CLM-1001/sign-off", headers=agent_headers)
    assert response.status_code == 401


def test_health_is_open(client: TestClient) -> None:
    assert client.get("/api/health").status_code == 200


def test_no_key_configured_refuses_every_key_request(make_app) -> None:  # type: ignore[no-untyped-def]
    client = TestClient(make_app(api_key=None))
    assert client.get("/api/claims", headers={"X-API-Key": TEST_KEY}).status_code == 401
    assert (
        client.post(
            "/api/claims/CLM-1001/decision", json=DECISION, headers={"X-API-Key": TEST_KEY}
        ).status_code
        == 401
    )
    assert client.get("/api/health").status_code == 200
    assert (
        client.get("/api/claims", headers={"Authorization": "Bearer dana-token"}).status_code == 200
    )


def test_unknown_api_path_is_404_json(client: TestClient) -> None:
    response = client.get("/api/nothing-here")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
