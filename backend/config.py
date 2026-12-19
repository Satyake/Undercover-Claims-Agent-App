"""Settings read from the environment. Nothing here reads .env; the entry points load it."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("UNDERCOVER_DATA_DIR", ROOT / "data"))
DASHBOARD_DIST = ROOT / "dashboard" / "dist"
DEFAULT_SQLITE = f"sqlite:///{(ROOT / 'backend' / 'store.db').as_posix()}"


@dataclass(frozen=True)
class Settings:
    database_url: str
    api_key: str | None
    jwks_url: str | None
    on_lambda: bool
    agent_service_url: str | None = None
    dashboard_dist: Path | None = DASHBOARD_DIST

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            database_url=normalise_database_url(os.environ.get("DATABASE_URL") or DEFAULT_SQLITE),
            api_key=os.environ.get("UNDERCOVER_API_KEY") or None,
            jwks_url=_jwks_url(),
            on_lambda=bool(os.environ.get("AWS_LAMBDA_FUNCTION_NAME")),
            agent_service_url=os.environ.get("AGENT_SERVICE_URL") or None,
        )


def _jwks_url() -> str | None:
    """Supabase's signing keys. Derived from VITE_SUPABASE_URL unless SUPABASE_JWKS_URL says otherwise."""
    explicit = os.environ.get("SUPABASE_JWKS_URL")
    if explicit:
        return explicit
    base = os.environ.get("VITE_SUPABASE_URL")
    return f"{base.rstrip('/')}/auth/v1/.well-known/jwks.json" if base else None


def normalise_database_url(url: str) -> str:
    """Use the psycopg 3 driver for Postgres URLs, whatever prefix they come with."""
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url
