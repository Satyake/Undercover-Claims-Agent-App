"""Shared test setup: a fresh SQLite database seeded from data/, and a stub sign-in checker. No test reaches Supabase, a model or AWS."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine

from backend.config import DATA_DIR, Settings
from backend.db import engine_for
from backend.main import create_app
from backend.seed import seed

TEST_KEY = "test-agent-key-0123456789abcdefghijklmnop"
HANDLER_EMAIL = "dana.whitfield@undercover.example"
TOKENS: dict[str, dict[str, Any]] = {
    "dana-token": {"email": HANDLER_EMAIL},
    "stranger-token": {"email": "nobody@example.com"},
}


def _verify(token: str) -> dict[str, Any]:
    import jwt

    if token not in TOKENS:
        raise jwt.InvalidTokenError("unknown token in test")
    return TOKENS[token]


@pytest.fixture
def make_app(tmp_path):  # type: ignore[no-untyped-def]
    engines: list[Engine] = []

    def build(api_key: str | None = TEST_KEY) -> FastAPI:
        db_file = tmp_path / f"store-{len(engines)}.db"
        url = f"sqlite:///{db_file.as_posix()}"
        engine = engine_for(url)
        engines.append(engine)
        seed(engine, DATA_DIR)
        settings = Settings(
            database_url=url, api_key=api_key, jwks_url=None, on_lambda=False, dashboard_dist=None
        )
        return create_app(settings, seed_on_start=False, verify_token=_verify, engine=engine)

    yield build
    for engine in engines:
        engine.dispose()


@pytest.fixture
def app(make_app):  # type: ignore[no-untyped-def]
    return make_app()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def agent_headers() -> dict[str, str]:
    return {"X-API-Key": TEST_KEY}


@pytest.fixture
def handler_headers() -> dict[str, str]:
    return {"Authorization": "Bearer dana-token"}
