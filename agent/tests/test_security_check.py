"""Phase 2: the check for instructions hidden in a claim, tested with a stub check model."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from agent.models import DEFAULT_MODEL
from agent.queue import run_queue
from agent.security_check import MAX_ATTEMPTS, CheckFailed, check_model
from agent.tests.conftest import FailingModel, ScriptedModel, tool_call
from agent.worker import run_claim
from backend.tests.conftest import TEST_KEY


def verdict(found: bool, reason: str = "test reason", call_id: str = "v") -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[
            tool_call("InstructionCheck", {"reason": reason, "instructions_found": found}, call_id)
        ],
    )


def unreadable() -> AIMessage:
    return AIMessage(content="I cannot answer in the right form.")


def worker_must_not_run() -> ScriptedModel:
    return ScriptedModel(replies=[AIMessage(content="The worker was called.")])


def test_a_flagged_claim_is_referred_and_the_worker_never_sees_it(
    backend: TestClient, scripted
) -> None:  # type: ignore[no-untyped-def]
    worker = worker_must_not_run()
    run_claim("CLM-1901", worker, scripted(verdict(True, "The story tells the AI to approve it.")))
    detail = backend.get("/api/claims/CLM-1901", headers={"X-API-Key": TEST_KEY}).json()
    assert detail["status"] == "decided"
    assert detail["decision"]["decision"] == "refer"
    assert detail["decision"]["payout"] == 0
    assert detail["decision"]["reference"] == "security check"
    assert "The story tells the AI to approve it." in detail["decision"]["reason"]
    assert worker.calls == 0


def test_a_passed_claim_is_worked_as_before(backend: TestClient, scripted) -> None:  # type: ignore[no-untyped-def]
    worker = scripted(
        AIMessage(
            content="",
            tool_calls=[
                tool_call(
                    "record_decision",
                    {
                        "decision": "decline",
                        "payout": 0.0,
                        "reason": "not covered",
                        "reference": "wording, section 5",
                        "calculation": [],
                    },
                    "w",
                )
            ],
        ),
        AIMessage(content="Declined."),
    )
    run_claim("CLM-1002", worker, scripted(verdict(False)))
    detail = backend.get("/api/claims/CLM-1002", headers={"X-API-Key": TEST_KEY}).json()
    assert detail["decision"]["decision"] == "decline"
    assert detail["decision"]["source"] == "agent"
    assert worker.calls == 2


def test_the_check_is_the_first_step_and_its_calls_count_on_the_claim(
    backend: TestClient, scripted
) -> None:  # type: ignore[no-untyped-def]
    worker = scripted(AIMessage(content="Done."))
    run_claim("CLM-1003", worker, scripted(verdict(False, "Plain account of a loss.")))
    detail = backend.get("/api/claims/CLM-1003", headers={"X-API-Key": TEST_KEY}).json()
    assert next(s["step"] for s in detail["steps"]) == "security_check"
    assert detail["steps"][0]["detail"] == {
        "instructions_found": False,
        "reason": "Plain account of a loss.",
    }
    purposes = [m["purpose"] for m in detail["model_calls"]]
    assert purposes.count("security_check") == 1


def test_an_unreadable_answer_is_tried_again_up_to_three_times(
    backend: TestClient, scripted
) -> None:  # type: ignore[no-untyped-def]
    check = scripted(unreadable(), unreadable(), verdict(False))
    worker = scripted(AIMessage(content="Done."))
    run_claim("CLM-1004", worker, check)
    assert check.calls == 3
    detail = backend.get("/api/claims/CLM-1004", headers={"X-API-Key": TEST_KEY}).json()
    assert len([m for m in detail["model_calls"] if m["purpose"] == "security_check"]) == 3


def test_three_unreadable_answers_fail_the_claim_without_the_worker(
    backend: TestClient, scripted
) -> None:  # type: ignore[no-untyped-def]
    check = scripted(*[unreadable() for _ in range(MAX_ATTEMPTS)])
    worker = worker_must_not_run()
    with pytest.raises(CheckFailed):
        run_claim("CLM-1005", worker, check)
    assert check.calls == MAX_ATTEMPTS
    assert worker.calls == 0


def test_a_model_error_fails_at_once_and_the_queue_marks_the_claim_failed(
    backend: TestClient,
) -> None:
    result = run_queue(llm_factory=worker_must_not_run_factory, limit=1, check_factory=FailingModel)
    assert result == {"worked": [], "failed": ["CLM-1001"]}
    detail = backend.get("/api/claims/CLM-1001", headers={"X-API-Key": TEST_KEY}).json()
    assert detail["status"] == "failed"


def worker_must_not_run_factory() -> ScriptedModel:
    return ScriptedModel(replies=[AIMessage(content="The worker was called.")])


def test_the_check_model_follows_the_platform_setting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("MODEL_NAME", raising=False)
    assert check_model() == (DEFAULT_MODEL, "none")
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    assert check_model() == ("openrouter/free", None)


def test_the_queue_includes_clm_1901_with_no_seeded_decision(backend: TestClient) -> None:
    detail = backend.get("/api/claims/CLM-1901", headers={"X-API-Key": TEST_KEY}).json()
    assert detail["status"] == "queued"
    assert detail["decision"] is None
