"""The one client every agent call goes through. The key is read on each request, so a .env loaded after import still applies."""

from __future__ import annotations

import os
from typing import Any

import httpx

DEFAULT_BACKEND = "http://127.0.0.1:8000"
_client: httpx.Client | None = None


class AgentConfigError(RuntimeError):
    pass


class BackendError(RuntimeError):
    def __init__(self, status: int, body: str) -> None:
        super().__init__(f"Backend answered {status}: {body}")
        self.status = status
        self.body = body


def set_client(client: Any) -> None:
    """Tests swap in a client that talks to the backend app directly (an httpx-style client)."""
    global _client
    _client = client


def client() -> httpx.Client:
    global _client
    if _client is None:
        _client = httpx.Client(
            base_url=os.environ.get("BACKEND_URL", DEFAULT_BACKEND), timeout=30.0
        )
    return _client


def call(method: str, path: str, **kwargs: Any) -> Any:
    key = os.environ.get("UNDERCOVER_API_KEY")
    if not key:
        raise AgentConfigError(
            "UNDERCOVER_API_KEY is not set, so the agent cannot call the backend"
        )
    headers = {"X-API-Key": key, **kwargs.pop("headers", {})}
    response = client().request(method, path, headers=headers, **kwargs)
    if response.status_code >= 400:
        raise BackendError(response.status_code, response.text)
    return response.json()
