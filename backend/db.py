"""Tables and the engine. Every table is prefixed `uc_` so it cannot collide with other tables in a shared database."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    create_engine,
    inspect,
)
from sqlalchemy.engine import Engine
from sqlalchemy.pool import NullPool

from backend.config import normalise_database_url

metadata = MetaData()


def _now() -> datetime:
    return datetime.now(UTC)


claims = Table(
    "uc_claims",
    metadata,
    Column("claim_id", String, primary_key=True),
    Column("policy_id", String, nullable=False),
    Column("customer_id", String, nullable=False),
    Column("claim_type", String, nullable=False),
    Column("status", String, nullable=False),
    Column("position", Integer, nullable=False),
    Column("body", JSON, nullable=False),
)
policies = Table(
    "uc_policies",
    metadata,
    Column("policy_id", String, primary_key=True),
    Column("body", JSON, nullable=False),
)
customers = Table(
    "uc_customers",
    metadata,
    Column("customer_id", String, primary_key=True),
    Column("body", JSON, nullable=False),
)
handlers = Table(
    "uc_handlers",
    metadata,
    Column("handler_id", String, primary_key=True),
    Column("name", String, nullable=False),
    Column("email", String, nullable=False, unique=True),
    Column("role", String, nullable=False),
    Column("can_approve_over_limit", Boolean, nullable=False),
)
settings = Table(
    "uc_settings",
    metadata,
    Column("key", String, primary_key=True),
    Column("body", JSON, nullable=False),
)
documents = Table(
    "uc_documents",
    metadata,
    Column("document", String, primary_key=True),
    Column("number", Integer, primary_key=True),
    Column("title", String, nullable=False),
    Column("text", Text, nullable=False),
)
decisions = Table(
    "uc_decisions",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("claim_id", String, nullable=False, index=True),
    Column("decision", String, nullable=False),
    Column("payout", Float, nullable=False),
    Column("reason", Text, nullable=False),
    Column("reference", String, nullable=False),
    Column("calculation", JSON, nullable=False),
    Column("over_approval_limit", Boolean, nullable=False),
    Column("source", String, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)
payments = Table(
    "uc_payments",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("claim_id", String, nullable=False, index=True),
    Column("amount", Float, nullable=False),
    Column("handler_id", String, nullable=True),
    Column("created_at", DateTime(timezone=True), nullable=False),
)
steps = Table(
    "uc_steps",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("claim_id", String, nullable=False, index=True),
    Column("seq", Integer, nullable=False),
    Column("step", String, nullable=False),
    Column("detail", JSON, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)
model_calls = Table(
    "uc_model_calls",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("claim_id", String, nullable=False, index=True),
    Column("purpose", String, nullable=False),
    Column("model", String, nullable=False),
    Column("input_tokens", Integer, nullable=False),
    Column("output_tokens", Integer, nullable=False),
    Column("cost", Float, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)


def engine_options(url: str, *, on_lambda: bool = False) -> dict[str, Any]:
    """How the engine pools connections. On Lambda each request opens its own connection and prepared statements are off,
    because the Supabase transaction pooler does not support them."""
    url = normalise_database_url(url)
    if on_lambda:
        options: dict[str, Any] = {"poolclass": NullPool}
        if url.startswith("postgresql"):
            options["connect_args"] = {"prepare_threshold": None}
        return options
    if url.startswith("sqlite"):
        return {"connect_args": {"check_same_thread": False}}
    return {"pool_size": 4, "max_overflow": 0}


def engine_for(url: str, *, on_lambda: bool = False) -> Engine:
    """One engine per process."""
    return create_engine(normalise_database_url(url), **engine_options(url, on_lambda=on_lambda))


def has_tables(engine: Engine) -> bool:
    return bool(inspect(engine).has_table("uc_claims"))


def create_schema(engine: Engine) -> None:
    metadata.create_all(engine)


def drop_schema(engine: Engine) -> None:
    metadata.drop_all(engine)


def now() -> datetime:
    return _now()
