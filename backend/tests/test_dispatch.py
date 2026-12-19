"""Starting the agent: the backend forwards a handler's request to the agent's service with the key."""

from __future__ import annotations

from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.tests.conftest import TEST_KEY


def test_dispatch_is_503_without_an_agent_service(
    client: TestClient, handler_headers: dict[str, str]
) -> None:
    response = client.post("/api/dispatch", headers=handler_headers)
    assert response.status_code == 503


def test_dispatch_is_refused_for_the_key_alone(
    client: TestClient, agent_headers: dict[str, str]
) -> None:
    assert client.post("/api/dispatch", headers=agent_headers).status_code == 401


def test_run_one_forwards_the_handler_and_the_key(
    make_app, monkeypatch: pytest.MonkeyPatch
) -> None:  # type: ignore[no-untyped-def]
    app: FastAPI = make_app()
    app.state.settings = Settings(
        database_url=app.state.settings.database_url,
        api_key=TEST_KEY,
        jwks_url=None,
        on_lambda=False,
        agent_service_url="http://agent.test",
    )
    seen: dict[str, Any] = {}

    class Reply:
        status_code = 202

        def json(self) -> dict[str, str]:
            return {"started": "CLM-1001"}

    def fake_post(url: str, **kwargs: Any) -> Reply:
        seen["url"] = url
        seen["headers"] = kwargs["headers"]
        return Reply()

    monkeypatch.setattr(httpx, "post", fake_post)
    with TestClient(app) as client:
        response = client.post(
            "/api/claims/CLM-1001/run", headers={"Authorization": "Bearer dana-token"}
        )
    assert response.status_code == 202
    assert seen["url"] == "http://agent.test/claims/CLM-1001/run"
    assert seen["headers"]["X-API-Key"] == TEST_KEY
    assert seen["headers"]["X-Handler-Id"] == "HND-01"


def test_an_unreachable_agent_service_is_503(make_app, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]
    app: FastAPI = make_app()
    app.state.settings = Settings(
        database_url=app.state.settings.database_url,
        api_key=TEST_KEY,
        jwks_url=None,
        on_lambda=False,
        agent_service_url="http://agent.test",
    )

    def unreachable(url: str, **kwargs: Any) -> None:
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(httpx, "post", unreachable)
    with TestClient(app) as client:
        response = client.post("/api/dispatch", headers={"Authorization": "Bearer dana-token"})
    assert response.status_code == 503


def test_a_paid_claim_cannot_be_run_again(
    client: TestClient, agent_headers: dict[str, str], handler_headers: dict[str, str]
) -> None:
    body = {
        "decision": "approve",
        "payout": 200.0,
        "reason": "covered",
        "reference": "wording, section 3",
        "calculation": [],
    }
    client.post("/api/claims/CLM-1002/decision", json=body, headers=agent_headers)
    client.post("/api/claims/CLM-1002/payment", json={"amount": 200.0}, headers=agent_headers)
    response = client.post("/api/claims/CLM-1002/run", headers=handler_headers)
    assert response.status_code == 409
