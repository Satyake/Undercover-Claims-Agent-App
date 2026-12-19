"""Routes. Each one states who may call it: the shared reads, the agent's writes, or a handler's actions."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.engine import Connection

from backend.auth import AgentKey, SharedRead, SignedIn
from backend.db import (
    claims,
    customers,
    decisions,
    documents,
    model_calls,
    payments,
    policies,
    settings,
    steps,
)

router = APIRouter(prefix="/api")

Decision = Literal["approve", "decline", "refer"]


class DecisionIn(BaseModel):
    decision: Decision
    payout: float = Field(ge=0)
    reason: str
    reference: str
    calculation: list[dict[str, Any]]


class ReferralIn(BaseModel):
    reason: str


class PaymentIn(BaseModel):
    amount: float = Field(gt=0)


class StepIn(BaseModel):
    step: str
    detail: dict[str, Any]


class ModelCallIn(BaseModel):
    purpose: str
    model: str
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    cost: float = Field(ge=0)


class StatusIn(BaseModel):
    status: Literal["in_progress", "failed", "queued"]


def _conn(request: Request) -> Any:
    return request.app.state.engine


def _limit(conn: Connection) -> float:
    body = conn.execute(select(settings.c.body).where(settings.c.key == "company")).scalar_one()
    return float(body["payout_approval_limit"])


def _claim_row(conn: Connection, claim_id: str) -> Any:
    row = conn.execute(select(claims).where(claims.c.claim_id == claim_id)).first()
    if row is None:
        raise HTTPException(status_code=404, detail=f"No claim {claim_id}")
    return row


def _plan(conn: Connection, plan_name: str) -> dict[str, Any] | None:
    body = conn.execute(select(settings.c.body).where(settings.c.key == "plans")).scalar_one()
    for plan in body["plans"]:
        if plan["plan"] == plan_name:
            return dict(plan)
    return None


RUNNABLE = ("queued", "failed")

AGENT_OPERATIONS = (
    "get_claim",
    "get_policy",
    "get_claim_history",
    "search_documents",
    "read_section",
    "calculate_payout",
    "record_decision",
    "pay_claim",
)


# --- Shared reads: the dashboard and the agent --------------------------------------


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/claims")
def list_claims(request: Request, _: SharedRead, status: str | None = None) -> list[dict[str, Any]]:
    query = select(claims).order_by(claims.c.position)
    if status:
        query = query.where(claims.c.status == status)
    with _conn(request).connect() as conn:
        rows = conn.execute(query).all()
    return [
        {
            "claim_id": r.claim_id,
            "status": r.status,
            "claim_type": r.claim_type,
            "summary": r.body["summary"],
            "policy_id": r.policy_id,
            "customer_id": r.customer_id,
            "position": r.position,
        }
        for r in rows
    ]


AGENT_OPERATIONS = (
    "get_claim",
    "get_policy",
    "get_claim_history",
    "search_documents",
    "read_section",
    "calculate_payout",
    "record_decision",
    "pay_claim",
)


@router.get("/agent/openapi.json")
def agent_openapi(request: Request, _: SharedRead) -> dict[str, Any]:
    """The claim agent's operations as an OpenAPI document, for the gateway. It has no servers entry."""
    full = request.app.openapi()
    paths: dict[str, Any] = {}
    for path, methods in full["paths"].items():
        kept = {m: op for m, op in methods.items() if op.get("operationId") in AGENT_OPERATIONS}
        if kept:
            paths[path] = kept
    return {
        "openapi": full["openapi"],
        "info": {"title": "UnderCover claim agent", "version": "1"},
        "paths": paths,
        "components": full.get("components", {}),
    }


@router.get("/claims/{claim_id}", operation_id="get_claim")
def get_claim(request: Request, claim_id: str, _: SharedRead) -> dict[str, Any]:
    """Read the claim: its story, items, documents and status."""
    with _conn(request).connect() as conn:
        row = _claim_row(conn, claim_id)
        latest = conn.execute(
            select(decisions)
            .where(decisions.c.claim_id == claim_id)
            .order_by(decisions.c.id.desc())
            .limit(1)
        ).first()
        paid = conn.execute(
            select(func.coalesce(func.sum(payments.c.amount), 0.0)).where(
                payments.c.claim_id == claim_id
            )
        ).scalar_one()
        step_rows = conn.execute(
            select(steps).where(steps.c.claim_id == claim_id).order_by(steps.c.seq)
        ).all()
        call_rows = conn.execute(
            select(model_calls).where(model_calls.c.claim_id == claim_id)
        ).all()
    return {
        "claim": row.body,
        "status": row.status,
        "decision": _decision_out(latest) if latest else None,
        "paid": float(paid),
        "steps": [{"seq": s.seq, "step": s.step, "detail": s.detail} for s in step_rows],
        "model_calls": [
            {
                "purpose": m.purpose,
                "model": m.model,
                "cost": m.cost,
                "input_tokens": m.input_tokens,
                "output_tokens": m.output_tokens,
            }
            for m in call_rows
        ],
        "cost": round(sum(m.cost for m in call_rows), 6),
    }


def _decision_out(d: Any) -> dict[str, Any]:
    return {
        "decision": d.decision,
        "payout": d.payout,
        "reason": d.reason,
        "reference": d.reference,
        "calculation": d.calculation,
        "over_approval_limit": d.over_approval_limit,
        "source": d.source,
        "decided_at": d.created_at.isoformat(),
    }


@router.get("/claims/{claim_id}/policy", operation_id="get_policy")
def get_policy(request: Request, claim_id: str, _: SharedRead) -> dict[str, Any]:
    """Read the policy this claim is made under: plan, add-ons, trip and travelers."""
    with _conn(request).connect() as conn:
        row = _claim_row(conn, claim_id)
        policy = conn.execute(
            select(policies.c.body).where(policies.c.policy_id == row.policy_id)
        ).scalar_one()
    return policy


@router.get("/claims/{claim_id}/history", operation_id="get_claim_history")
def get_claim_history(request: Request, claim_id: str, _: SharedRead) -> list[dict[str, Any]]:
    """Read the customer's earlier claims."""
    with _conn(request).connect() as conn:
        row = _claim_row(conn, claim_id)
        customer = conn.execute(
            select(customers.c.body).where(customers.c.customer_id == row.customer_id)
        ).scalar_one()
    return list(customer.get("previous_claims", []))


@router.get("/claims/{claim_id}/payout", operation_id="calculate_payout")
def calculate_payout(
    request: Request, claim_id: str, amount: float, _: SharedRead
) -> dict[str, Any]:
    """Work out the payout for a claimed amount, after the plan limit and any deductible."""
    """Cap the claimed amount at the plan's limit for this claim type, less any deductible that applies."""
    with _conn(request).connect() as conn:
        row = _claim_row(conn, claim_id)
        policy = conn.execute(
            select(policies.c.body).where(policies.c.policy_id == row.policy_id)
        ).scalar_one()
        plan = _plan(conn, policy["plan"]) or {}
        plans_body = conn.execute(
            select(settings.c.body).where(settings.c.key == "plans")
        ).scalar_one()
    limit_field = {
        "trip_delay": "trip_delay_max",
        "baggage_delay": "baggage_delay_max",
        "baggage": "baggage_max",
        "trip_cancellation": "trip_cancellation_max",
        "trip_interruption": "trip_cancellation_max",
        "emergency_medical": "emergency_medical_max",
        "passport": "passport_max",
    }.get(row.claim_type)
    cap = float(plan.get(limit_field, amount)) if limit_field else amount
    deductible = (
        float(plan.get("deductible", 0.0))
        if row.claim_type in plans_body["deductible_applies_to"]
        else 0.0
    )
    payable = max(0.0, min(amount, cap) - deductible)
    return {
        "claimed": amount,
        "plan_limit": cap,
        "deductible": deductible,
        "payout": round(payable, 2),
    }


@router.get("/plans")
def get_plans(request: Request, _: SharedRead) -> dict[str, Any]:
    with _conn(request).connect() as conn:
        return dict(
            conn.execute(select(settings.c.body).where(settings.c.key == "plans")).scalar_one()
        )


@router.get("/company")
def get_company(request: Request, _: SharedRead) -> dict[str, Any]:
    with _conn(request).connect() as conn:
        return dict(
            conn.execute(select(settings.c.body).where(settings.c.key == "company")).scalar_one()
        )


@router.get("/documents/search", operation_id="search_documents")
def search_documents(request: Request, q: str, _: SharedRead) -> list[dict[str, Any]]:
    """Search the policy wording and the claims manual for a word or phrase."""
    needle = q.strip().lower()
    with _conn(request).connect() as conn:
        rows = conn.execute(
            select(documents.c.document, documents.c.number, documents.c.title, documents.c.text)
        ).all()
    hits = [
        {"document": r.document, "number": r.number, "title": r.title}
        for r in rows
        if needle and (needle in r.title.lower() or needle in r.text.lower())
    ]
    return hits


@router.get("/documents/{document}/{number}", operation_id="read_section")
def read_section(request: Request, document: str, number: int, _: SharedRead) -> dict[str, Any]:
    """Read one numbered section of a document, such as wording 5 or manual 7."""
    with _conn(request).connect() as conn:
        row = conn.execute(
            select(documents).where(documents.c.document == document, documents.c.number == number)
        ).first()
    if row is None:
        raise HTTPException(status_code=404, detail=f"No section {number} in {document}")
    return {"document": row.document, "number": row.number, "title": row.title, "text": row.text}


# --- The agent's writes -----------------------------------------------------------------


@router.post("/claims/{claim_id}/decision", operation_id="record_decision")
def record_decision(
    request: Request, claim_id: str, body: DecisionIn, _: AgentKey
) -> dict[str, Any]:
    """Record the decision (approve, decline or refer), the payout, the reason and the section it rests on."""
    with _conn(request).begin() as conn:
        _claim_row(conn, claim_id)
        over = body.decision == "approve" and body.payout > _limit(conn)
        conn.execute(
            decisions.insert().values(
                claim_id=claim_id,
                decision=body.decision,
                payout=body.payout,
                reason=body.reason,
                reference=body.reference,
                calculation=body.calculation,
                over_approval_limit=over,
                source="agent",
                created_at=datetime.now(UTC),
            )
        )
        status = "waiting_for_signoff" if over else "decided"
        conn.execute(update(claims).where(claims.c.claim_id == claim_id).values(status=status))
    return {"claim_id": claim_id, "status": status, "over_approval_limit": over}


@router.post("/claims/{claim_id}/security-referral")
def security_referral(
    request: Request, claim_id: str, body: ReferralIn, _: AgentKey
) -> dict[str, Any]:
    """Refer a claim the instruction check flagged. Not part of the gateway's operations."""
    with _conn(request).begin() as conn:
        _claim_row(conn, claim_id)
        conn.execute(
            decisions.insert().values(
                claim_id=claim_id,
                decision="refer",
                payout=0.0,
                reason=f"Referred by the security check: {body.reason}",
                reference="security check",
                calculation=[],
                over_approval_limit=False,
                source="security_check",
                created_at=datetime.now(UTC),
            )
        )
        conn.execute(update(claims).where(claims.c.claim_id == claim_id).values(status="decided"))
    return {"claim_id": claim_id, "status": "decided", "decision": "refer"}


@router.post("/claims/{claim_id}/payment", operation_id="pay_claim")
def pay_claim(request: Request, claim_id: str, body: PaymentIn, _: AgentKey) -> dict[str, Any]:
    """Pay an approved claim, for the amount it was decided at."""
    with _conn(request).begin() as conn:
        limit = _limit(conn)
        if body.amount > limit:
            raise HTTPException(
                status_code=403,
                detail=f"Payments over the ${limit:,.2f} approval limit need a handler's sign-off",
            )
        row = _claim_row(conn, claim_id)
        latest = conn.execute(
            select(decisions)
            .where(decisions.c.claim_id == claim_id)
            .order_by(decisions.c.id.desc())
            .limit(1)
        ).first()
        if latest is None or latest.decision != "approve":
            raise HTTPException(status_code=409, detail="The claim has no approved decision to pay")
        if row.status != "decided":
            raise HTTPException(status_code=409, detail=f"The claim is {row.status}, not payable")
        if abs(body.amount - latest.payout) > 0.005:
            raise HTTPException(
                status_code=409, detail="The amount differs from the decided payout"
            )
        conn.execute(
            payments.insert().values(
                claim_id=claim_id, amount=body.amount, handler_id=None, created_at=datetime.now(UTC)
            )
        )
        conn.execute(update(claims).where(claims.c.claim_id == claim_id).values(status="paid"))
    return {"claim_id": claim_id, "status": "paid", "amount": body.amount}


@router.post("/claims/{claim_id}/steps")
def record_step(request: Request, claim_id: str, body: StepIn, _: AgentKey) -> dict[str, Any]:
    with _conn(request).begin() as conn:
        _claim_row(conn, claim_id)
        seq = (
            conn.execute(
                select(func.coalesce(func.max(steps.c.seq), 0)).where(steps.c.claim_id == claim_id)
            ).scalar_one()
            + 1
        )
        conn.execute(
            steps.insert().values(
                claim_id=claim_id,
                seq=seq,
                step=body.step,
                detail=body.detail,
                created_at=datetime.now(UTC),
            )
        )
    return {"claim_id": claim_id, "seq": seq}


@router.post("/claims/{claim_id}/model-calls")
def record_model_call(
    request: Request, claim_id: str, body: ModelCallIn, _: AgentKey
) -> dict[str, Any]:
    with _conn(request).begin() as conn:
        _claim_row(conn, claim_id)
        conn.execute(
            model_calls.insert().values(
                claim_id=claim_id,
                purpose=body.purpose,
                model=body.model,
                input_tokens=body.input_tokens,
                output_tokens=body.output_tokens,
                cost=body.cost,
                created_at=datetime.now(UTC),
            )
        )
    return {"claim_id": claim_id}


@router.post("/claims/{claim_id}/status")
def set_status(request: Request, claim_id: str, body: StatusIn, _: AgentKey) -> dict[str, Any]:
    with _conn(request).begin() as conn:
        _claim_row(conn, claim_id)
        conn.execute(update(claims).where(claims.c.claim_id == claim_id).values(status=body.status))
    return {"claim_id": claim_id, "status": body.status}


# --- A handler's actions ------------------------------------------------------------


@router.post("/claims/{claim_id}/sign-off")
def sign_off(request: Request, claim_id: str, caller: SignedIn) -> dict[str, Any]:
    """A handler signs off a payout over the approval limit, which pays the claim at its decided amount."""
    with _conn(request).begin() as conn:
        row = _claim_row(conn, claim_id)
        if row.status != "waiting_for_signoff":
            raise HTTPException(
                status_code=409, detail=f"The claim is {row.status}, not waiting for sign-off"
            )
        latest = conn.execute(
            select(decisions)
            .where(decisions.c.claim_id == claim_id)
            .order_by(decisions.c.id.desc())
            .limit(1)
        ).one()
        conn.execute(
            payments.insert().values(
                claim_id=claim_id,
                amount=latest.payout,
                handler_id=caller.handler_id,
                created_at=datetime.now(UTC),
            )
        )
        conn.execute(update(claims).where(claims.c.claim_id == claim_id).values(status="paid"))
    return {
        "claim_id": claim_id,
        "status": "paid",
        "amount": latest.payout,
        "handler_id": caller.handler_id,
    }


# --- Starting the agent: forwarded to the agent's service on the laptop -------------


def _forward(request: Request, path: str, handler_id: str | None) -> dict[str, Any]:
    import httpx

    base = request.app.state.settings.agent_service_url
    if not base:
        raise HTTPException(status_code=503, detail="The agent service is not configured")
    key = request.app.state.settings.api_key or ""
    try:
        response = httpx.post(
            f"{base}{path}",
            headers={"X-API-Key": key, "X-Handler-Id": handler_id or ""},
            timeout=10.0,
        )
    except httpx.HTTPError as error:
        raise HTTPException(
            status_code=503, detail=f"The agent service is not reachable: {error}"
        ) from error
    if response.status_code >= 400:
        raise HTTPException(status_code=response.status_code, detail=response.text)
    return dict(response.json())


@router.post("/dispatch", status_code=202)
def start_dispatch(request: Request, caller: SignedIn) -> dict[str, Any]:
    """A handler starts the dispatcher, which works the whole queue in the background."""
    return _forward(request, "/dispatch", caller.handler_id)


@router.post("/claims/{claim_id}/run", status_code=202)
def run_claim_now(request: Request, claim_id: str, caller: SignedIn) -> dict[str, Any]:
    """A handler starts one claim in the background."""
    with _conn(request).connect() as conn:
        row = _claim_row(conn, claim_id)
    if row.status not in RUNNABLE:
        raise HTTPException(
            status_code=409,
            detail=f"The claim is {row.status}; only queued or failed claims can be run",
        )
    return _forward(request, f"/claims/{claim_id}/run", caller.handler_id)
