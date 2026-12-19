"""The agent's service on the laptop. Only the backend calls it, with the agent key, and it works claims in the background."""

from __future__ import annotations

import os
import secrets
import threading
from typing import Any

from fastapi import FastAPI, Header, HTTPException

from agent import api
from agent.queue import run_queue
from agent.worker import run_claim

_lock = threading.Lock()


def _check_key(supplied: str | None) -> None:
    configured = os.environ.get("UNDERCOVER_API_KEY")
    if not configured:
        raise HTTPException(status_code=503, detail="UNDERCOVER_API_KEY is not set")
    if not supplied or not secrets.compare_digest(supplied.encode(), configured.encode()):
        raise HTTPException(status_code=401, detail="A valid agent key is required")


def _start(work: Any, started_by: str | None, label: str) -> dict[str, str]:
    if not _lock.acquire(blocking=False):
        raise HTTPException(status_code=409, detail="A run is already in progress")

    def runner() -> None:
        try:
            work()
        finally:
            _lock.release()

    threading.Thread(target=runner, daemon=True).start()
    return {"started": label, "by": started_by or ""}


def create_service() -> FastAPI:
    service = FastAPI(title="UnderCover agent service")

    @service.post("/dispatch", status_code=202)
    def dispatch(
        x_api_key: str | None = Header(default=None),
        x_handler_id: str | None = Header(default=None),
    ) -> dict[str, str]:
        _check_key(x_api_key)
        return _start(lambda: run_queue(), x_handler_id, "queue")

    @service.post("/claims/{claim_id}/run", status_code=202)
    def run_one(
        claim_id: str,
        x_api_key: str | None = Header(default=None),
        x_handler_id: str | None = Header(default=None),
    ) -> dict[str, str]:
        _check_key(x_api_key)

        def work() -> None:
            api.record_step(claim_id, "started by a handler", {"handler_id": x_handler_id or ""})
            run_claim(claim_id)

        return _start(work, x_handler_id, claim_id)

    return service


# `npm run dev` loads .env with `uv run --env-file .env`, so importing this module never reads it.
service = create_service()
