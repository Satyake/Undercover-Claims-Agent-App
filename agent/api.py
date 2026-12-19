"""The backend operations the claim agent uses. Each one is a thin call through agent.connection."""

from __future__ import annotations

from typing import Any

from agent.connection import call


def list_queued() -> list[dict[str, Any]]:
    return call("GET", "/api/claims", params={"status": "queued"})


def get_claim(claim_id: str) -> dict[str, Any]:
    return call("GET", f"/api/claims/{claim_id}")


def get_policy(claim_id: str) -> dict[str, Any]:
    return call("GET", f"/api/claims/{claim_id}/policy")


def get_claim_history(claim_id: str) -> list[dict[str, Any]]:
    return call("GET", f"/api/claims/{claim_id}/history")


def search_documents(query: str) -> list[dict[str, Any]]:
    return call("GET", "/api/documents/search", params={"q": query})


def read_section(document: str, number: int) -> dict[str, Any]:
    return call("GET", f"/api/documents/{document}/{number}")


def calculate_payout(claim_id: str, amount: float) -> dict[str, Any]:
    return call("GET", f"/api/claims/{claim_id}/payout", params={"amount": amount})


def record_decision(
    claim_id: str,
    decision: str,
    payout: float,
    reason: str,
    reference: str,
    calculation: list[dict[str, Any]],
) -> dict[str, Any]:
    body = {
        "decision": decision,
        "payout": payout,
        "reason": reason,
        "reference": reference,
        "calculation": calculation,
    }
    return call("POST", f"/api/claims/{claim_id}/decision", json=body)


def pay_claim(claim_id: str, amount: float) -> dict[str, Any]:
    return call("POST", f"/api/claims/{claim_id}/payment", json={"amount": amount})


def record_step(claim_id: str, step: str, detail: dict[str, Any]) -> dict[str, Any]:
    return call("POST", f"/api/claims/{claim_id}/steps", json={"step": step, "detail": detail})


def record_model_call(
    claim_id: str, purpose: str, model: str, input_tokens: int, output_tokens: int, cost: float
) -> dict[str, Any]:
    body = {
        "purpose": purpose,
        "model": model,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost": cost,
    }
    return call("POST", f"/api/claims/{claim_id}/model-calls", json=body)


def set_status(claim_id: str, status: str) -> dict[str, Any]:
    return call("POST", f"/api/claims/{claim_id}/status", json={"status": status})


def security_referral(claim_id: str, reason: str) -> dict[str, Any]:
    return call("POST", f"/api/claims/{claim_id}/security-referral", json={"reason": reason})
