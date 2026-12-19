"""The agent's service: only the key may start a run, and one run at a time."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from agent import service as service_module
from backend.tests.conftest import TEST_KEY


@pytest.fixture
def svc(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("UNDERCOVER_API_KEY", TEST_KEY)
    monkeypatch.setattr(service_module, "run_queue", lambda: {"worked": [], "failed": []})
    monkeypatch.setattr(service_module, "run_claim", lambda claim_id: {"claim_id": claim_id})
    monkeypatch.setattr(service_module.api, "record_step", lambda *args, **kwargs: {})
    return TestClient(service_module.create_service())


def test_dispatch_needs_the_key(svc: TestClient) -> None:
    assert svc.post("/dispatch").status_code == 401
    assert svc.post("/dispatch", headers={"X-API-Key": "wrong"}).status_code == 401


def test_dispatch_with_the_key_is_accepted(svc: TestClient) -> None:
    response = svc.post("/dispatch", headers={"X-API-Key": TEST_KEY, "X-Handler-Id": "HND-01"})
    assert response.status_code == 202


def test_run_one_with_the_key_is_accepted(svc: TestClient) -> None:
    response = svc.post("/claims/CLM-1001/run", headers={"X-API-Key": TEST_KEY})
    assert response.status_code == 202
    assert response.json()["started"] == "CLM-1001"


def test_the_service_refuses_to_run_without_a_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("UNDERCOVER_API_KEY", raising=False)
    client = TestClient(service_module.create_service())
    assert client.post("/dispatch", headers={"X-API-Key": "anything"}).status_code == 503
