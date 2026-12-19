"""The backend. `backend.main:app` runs it on a web server; `backend.main.handler` is the Lambda entry point."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

from backend.api import router
from backend.auth import default_token_verifier
from backend.config import DATA_DIR, Settings
from backend.db import engine_for, has_tables


def create_app(
    settings: Settings,
    *,
    seed_on_start: bool = True,
    verify_token: Callable[[str], dict[str, Any]] | None = None,
    engine: Any = None,
) -> FastAPI:
    """Build the app. Tests pass their own engine and token checker; the entry points use the environment."""
    db = engine or engine_for(settings.database_url, on_lambda=settings.on_lambda)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        # Seeds an empty database on a laptop. Lambda runs with lifespan off, so nothing seeds there.
        if seed_on_start and not has_tables(db):
            from backend.seed import seed

            seed(db, DATA_DIR)
        yield

    app = FastAPI(title="UnderCover", lifespan=lifespan)
    app.state.settings = settings
    app.state.engine = db
    app.state.verify_token = verify_token or default_token_verifier(settings.jwks_url)
    app.include_router(router)
    if (dist := settings.dashboard_dist) is not None and dist.is_dir():
        _serve_dashboard(app, dist)

    return app


def _serve_dashboard(app: FastAPI, dist: Path) -> None:
    """Serve the built dashboard at /. Real files keep their paths; any other path outside /api/ gets index.html."""
    root = dist.resolve()

    @app.get("/{full_path:path}", include_in_schema=False)
    def dashboard(full_path: str) -> FileResponse:
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not Found")
        candidate = (root / full_path).resolve()
        if full_path and candidate.is_file() and candidate.is_relative_to(root):
            return FileResponse(candidate)
        return FileResponse(root / "index.html")


def _app_from_environment() -> FastAPI:
    return create_app(Settings.from_env())


app = _app_from_environment()

try:
    from mangum import Mangum

    handler = Mangum(app, lifespan="off")
except ImportError:  # the server group is not installed; the handler is only needed on Lambda
    handler = None
