"""Who may call what. The agent's key never stands in for a handler, and a handler's token never stands in for the key."""

from __future__ import annotations

import logging
import secrets
from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated, Any, Literal

import jwt
from fastapi import Depends, HTTPException, Request
from jwt import PyJWKClient
from sqlalchemy import select

from backend.db import handlers

logger = logging.getLogger(__name__)

Kind = Literal["agent", "handler"]


@dataclass(frozen=True)
class Caller:
    kind: Kind
    handler_id: str | None = None


def key_matches(request: Request) -> bool:
    """Constant-time comparison. With no key configured, nothing matches."""
    configured: str | None = request.app.state.settings.api_key
    supplied = request.headers.get("x-api-key")
    if not configured or not supplied:
        return False
    return secrets.compare_digest(supplied.encode(), configured.encode())


def verify_supabase_token(request: Request, token: str) -> dict[str, Any]:
    """Check a Supabase access token. Tests replace app.state.verify_token with a stub."""
    verifier = request.app.state.verify_token
    return verifier(token)


@lru_cache(maxsize=4)
def _jwk_client(jwks_url: str) -> PyJWKClient:
    """One client per signing-key address, so the keys are fetched once and reused."""
    return PyJWKClient(jwks_url)


def default_token_verifier(jwks_url: str | None):  # type: ignore[no-untyped-def]
    def verify(token: str) -> dict[str, Any]:
        if not jwks_url:
            raise jwt.InvalidTokenError("SUPABASE_JWKS_URL is not set")
        key = _jwk_client(jwks_url).get_signing_key_from_jwt(token).key
        return jwt.decode(
            token,
            key,
            algorithms=["RS256", "ES256"],
            audience="authenticated",
            # Small clock differences between this machine and Supabase are allowed.
            leeway=30,
        )

    return verify


def _signed_in_handler(request: Request) -> Caller | None:
    header = request.headers.get("authorization", "")
    if not header.startswith("Bearer "):
        return None
    try:
        claims = verify_supabase_token(request, header[len("Bearer ") :])
    except jwt.PyJWTError as error:
        # The reason is logged; the token itself never is.
        logger.warning("Sign-in refused: %s", type(error).__name__)
        return None
    email = str(claims.get("email", "")).lower()
    if not email:
        return None
    with request.app.state.engine.connect() as conn:
        row = conn.execute(select(handlers.c.handler_id).where(handlers.c.email == email)).first()
    if row is None:
        raise HTTPException(status_code=403, detail="Signed in, but not a claims handler")
    return Caller(kind="handler", handler_id=row.handler_id)


def agent_key(request: Request) -> Caller:
    """Routes only the agent's side calls. A handler's sign-in is refused here."""
    if not key_matches(request):
        raise HTTPException(status_code=401, detail="A valid agent key is required")
    return Caller(kind="agent")


def shared_read(request: Request) -> Caller:
    """Reads both the dashboard and the agent use: the key, or a signed-in handler."""
    if key_matches(request):
        return Caller(kind="agent")
    handler = _signed_in_handler(request)
    if handler is not None:
        return handler
    raise HTTPException(status_code=401, detail="Sign in or send the agent key")


def signed_in_handler(request: Request) -> Caller:
    """Dashboard actions. The key alone is refused."""
    handler = _signed_in_handler(request)
    if handler is None:
        raise HTTPException(status_code=401, detail="Sign in as a claims handler")
    return handler


# Dependency aliases, so route signatures carry no call in their defaults.
AgentKey = Annotated[Caller, Depends(agent_key)]
SharedRead = Annotated[Caller, Depends(shared_read)]
SignedIn = Annotated[Caller, Depends(signed_in_handler)]
