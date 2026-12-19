"""The dispatcher: works every queued claim in turn. A claim that fails is marked failed and the run carries on."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from langchain_core.language_models.chat_models import BaseChatModel

from agent import api
from agent.worker import run_claim


def run_queue(
    llm_factory: Callable[[], BaseChatModel] | None = None,
    limit: int | None = None,
    check_factory: Callable[[], BaseChatModel] | None = None,
) -> dict[str, Any]:
    queued = api.list_queued()
    if limit is not None:
        queued = queued[:limit]
    done: list[str] = []
    failed: list[str] = []
    for claim in queued:
        claim_id = claim["claim_id"]
        try:
            run_claim(
                claim_id,
                llm_factory() if llm_factory else None,
                check_factory() if check_factory else None,
            )
            done.append(claim_id)
        except Exception as error:  # noqa: BLE001 - one claim's failure must not stop the run
            api.set_status(claim_id, "failed")
            api.record_step(claim_id, "failed", {"error": str(error)[:500]})
            failed.append(claim_id)
    return {"worked": done, "failed": failed}
