"""Phase 4: the Lambda handler, the dashboard served from the backend, and the database connections on Lambda."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from mangum import Mangum
from sqlalchemy import event, inspect
from sqlalchemy.pool import NullPool

from backend.config import DATA_DIR, Settings
from backend.db import engine_for, engine_options
from backend.main import create_app
from backend.seed import seed
from backend.tests.conftest import TEST_KEY


def function_url_event(path: str, method: str = "GET") -> dict[str, object]:
    return {
        "version": "2.0",
        "routeKey": "$default",
        "rawPath": path,
        "rawQueryString": "",
        "headers": {"host": "example.lambda-url.test"},
        "requestContext": {
            "http": {
                "method": method,
                "path": path,
                "protocol": "HTTP/1.1",
                "sourceIp": "203.0.113.5",
                "userAgent": "test",
            },
            "stage": "$default",
            "requestId": "test-request",
            "time": "01/Jan/2026:00:00:00 +0000",
            "timeEpoch": 1767225600000,
        },
        "isBase64Encoded": False,
    }


CONTEXT: Any = SimpleNamespace(
    aws_request_id="test-request",
    function_name="undercover",
    memory_limit_in_mb=512,
    invoked_function_arn="arn:aws:lambda:eu-west-1:000000000000:function:undercover",
    get_remaining_time_in_millis=lambda: 30000,
)


def dist_with_index(tmp_path: Path) -> Path:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>UnderCover dashboard</html>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log('app')", encoding="utf-8")
    return dist


@pytest.fixture
def lambda_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    url = f"sqlite:///{(tmp_path / 'lambda.db').as_posix()}"
    engine = engine_for(url)
    seed(engine, DATA_DIR)
    settings = Settings(
        database_url=url,
        api_key=TEST_KEY,
        jwks_url=None,
        on_lambda=True,
        dashboard_dist=dist_with_index(tmp_path),
    )
    app = create_app(settings, seed_on_start=True, verify_token=lambda token: {}, engine=engine)
    yield app
    engine.dispose()


def test_the_lambda_handler_answers_health_from_a_function_url_event(lambda_app) -> None:  # type: ignore[no-untyped-def]
    handler = Mangum(lambda_app, lifespan="off")
    reply = handler(function_url_event("/api/health"), CONTEXT)
    assert reply["statusCode"] == 200
    assert "ok" in reply["body"]


def test_the_lambda_handler_serves_index_for_root_and_a_dashboard_page(lambda_app) -> None:  # type: ignore[no-untyped-def]
    handler = Mangum(lambda_app, lifespan="off")
    for path in ("/", "/claims/CLM-1001"):
        reply = handler(function_url_event(path), CONTEXT)
        assert reply["statusCode"] == 200, path
        assert "UnderCover dashboard" in reply["body"], path


def test_the_lambda_handler_does_not_seed_on_start(tmp_path: Path) -> None:
    url = f"sqlite:///{(tmp_path / 'empty.db').as_posix()}"
    engine = engine_for(url)
    settings = Settings(
        database_url=url, api_key=TEST_KEY, jwks_url=None, on_lambda=True, dashboard_dist=None
    )
    app = create_app(settings, seed_on_start=True, verify_token=lambda token: {}, engine=engine)
    handler = Mangum(app, lifespan="off")
    handler(function_url_event("/api/health"), CONTEXT)
    assert "uc_claims" not in inspect(engine).get_table_names()
    engine.dispose()


def test_dashboard_files_are_served_at_their_paths_and_other_paths_get_index(lambda_app) -> None:  # type: ignore[no-untyped-def]
    client = TestClient(lambda_app)
    assert client.get("/assets/app.js").text == "console.log('app')"
    assert "UnderCover dashboard" in client.get("/queue/anything").text
    assert "UnderCover dashboard" in client.get("/").text


def test_unknown_api_paths_stay_json_404(lambda_app) -> None:  # type: ignore[no-untyped-def]
    client = TestClient(lambda_app)
    response = client.get("/api/does-not-exist")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")


def test_paths_outside_the_dist_folder_are_not_served(lambda_app, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    (tmp_path / "secret.txt").write_text("not for the dashboard", encoding="utf-8")
    client = TestClient(lambda_app)
    response = client.get("/..%2Fsecret.txt")
    assert "not for the dashboard" not in response.text


def test_without_a_dashboard_build_the_root_is_not_served(make_app) -> None:  # type: ignore[no-untyped-def]
    client = TestClient(make_app())
    assert client.get("/").status_code == 404
    assert client.get("/api/health").status_code == 200


def test_on_lambda_each_request_opens_its_own_connection(tmp_path: Path) -> None:
    url = f"sqlite:///{(tmp_path / 'per-request.db').as_posix()}"
    engine = engine_for(url, on_lambda=True)
    assert isinstance(engine.pool, NullPool)
    opened: list[int] = []
    event.listen(engine, "connect", lambda *_: opened.append(1))
    for _ in range(2):
        with engine.connect():
            pass
    assert len(opened) == 2
    engine.dispose()


def test_on_lambda_prepared_statements_are_off_for_postgres() -> None:
    options = engine_options("postgresql://user:pw@pooler.example:6543/postgres", on_lambda=True)
    assert options["poolclass"] is NullPool
    assert options["connect_args"] == {"prepare_threshold": None}


def test_off_lambda_connections_are_pooled_as_before() -> None:
    options = engine_options("postgresql://user:pw@db.example:5432/postgres", on_lambda=False)
    assert "poolclass" not in options
    assert options["pool_size"] == 4


def test_settings_derive_the_signing_keys_from_the_supabase_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("SUPABASE_JWKS_URL", raising=False)
    monkeypatch.setenv("VITE_SUPABASE_URL", "https://project.supabase.co/")
    assert (
        Settings.from_env().jwks_url == "https://project.supabase.co/auth/v1/.well-known/jwks.json"
    )
