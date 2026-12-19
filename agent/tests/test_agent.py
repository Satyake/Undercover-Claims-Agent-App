"""Phase 1: the agent's key, and the worker and dispatcher against the real backend."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from agent.connection import AgentConfigError, BackendError, call
from agent.queue import run_queue
from agent.tests.conftest import FailingModel, ScriptedModel, tool_call
from agent.worker import run_claim
from backend.tests.conftest import TEST_KEY


def test_a_call_without_the_key_is_refused(
    backend: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("UNDERCOVER_API_KEY", raising=False)
    with pytest.raises(AgentConfigError):
        call("GET", "/api/claims")


def test_the_key_is_read_on_each_request(
    backend: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("UNDERCOVER_API_KEY", "wrong-key-that-is-long-enough-for-the-check-xxxxxxxx")
    with pytest.raises(BackendError) as refused:
        call("POST", "/api/claims/CLM-1001/status", json={"status": "queued"})
    assert refused.value.status == 401
    monkeypatch.setenv("UNDERCOVER_API_KEY", TEST_KEY)
    assert (
        call("POST", "/api/claims/CLM-1001/status", json={"status": "queued"})["status"] == "queued"
    )


def test_worker_pays_an_approval_under_the_limit(backend: TestClient, scripted) -> None:  # type: ignore[no-untyped-def]
    check = scripted(
        AIMessage(
            content="",
            tool_calls=[
                tool_call(
                    "InstructionCheck", {"reason": "plain loss", "instructions_found": False}, "k"
                )
            ],
        )
    )
    model = scripted(
        AIMessage(content="", tool_calls=[tool_call("get_claim", {}, "a")]),
        AIMessage(
            content="",
            tool_calls=[
                tool_call(
                    "record_decision",
                    {
                        "decision": "approve",
                        "payout": 300.0,
                        "reason": "covered",
                        "reference": "wording, section 3",
                        "calculation": [],
                    },
                    "b",
                )
            ],
        ),
        AIMessage(content="", tool_calls=[tool_call("pay_claim", {"amount": 300.0}, "c")]),
        AIMessage(content="Approved and paid."),
    )
    run_claim("CLM-1003", model, check)
    detail = backend.get("/api/claims/CLM-1003", headers={"X-API-Key": TEST_KEY}).json()
    assert detail["status"] == "paid"
    assert detail["paid"] == 300.0
    assert [s["step"] for s in detail["steps"]] == ["security_check", "start", "finished"]
    assert sorted(m["purpose"] for m in detail["model_calls"]) == ["security_check", "work"]


def test_worker_refers_an_over_limit_approval_without_paying(backend: TestClient, scripted) -> None:  # type: ignore[no-untyped-def]
    model = scripted(
        AIMessage(
            content="",
            tool_calls=[
                tool_call(
                    "record_decision",
                    {
                        "decision": "approve",
                        "payout": 1500.0,
                        "reason": "covered",
                        "reference": "wording, section 3",
                        "calculation": [],
                    },
                    "a",
                )
            ],
        ),
        AIMessage(content="Waiting for sign-off."),
    )
    check = ScriptedModel(
        replies=[
            AIMessage(
                content="",
                tool_calls=[
                    tool_call(
                        "InstructionCheck",
                        {"reason": "plain loss", "instructions_found": False},
                        "k",
                    )
                ],
            )
        ]
    )
    run_claim("CLM-1004", model, check)
    detail = backend.get("/api/claims/CLM-1004", headers={"X-API-Key": TEST_KEY}).json()
    assert detail["status"] == "waiting_for_signoff"
    assert detail["paid"] == 0


def test_the_dispatcher_marks_a_failed_claim_and_carries_on(backend: TestClient) -> None:
    result = run_queue(llm_factory=FailingModel, limit=2)
    assert result == {"worked": [], "failed": ["CLM-1001", "CLM-1002"]}
    for claim_id in ("CLM-1001", "CLM-1002"):
        detail = backend.get(f"/api/claims/{claim_id}", headers={"X-API-Key": TEST_KEY}).json()
        assert detail["status"] == "failed"
