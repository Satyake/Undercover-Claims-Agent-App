"""Which model the platform uses. MODEL_NAME is read here and nowhere else."""

from __future__ import annotations

import os

from langchain_core.language_models.chat_models import BaseChatModel
from pydantic import SecretStr

DEFAULT_MODEL = "openai/gpt-6-luna"
OPENROUTER_URL = "https://openrouter.ai/api/v1"


def configured_model() -> str | None:
    """The one model the platform runs on, when MODEL_NAME sets it."""
    return os.environ.get("MODEL_NAME") or None


def chat_model(
    name: str, *, reasoning_effort: str | None = None, temperature: float = 0.0
) -> BaseChatModel:
    from langchain_openai import ChatOpenAI

    extra_body = (
        {"reasoning": {"effort": reasoning_effort}} if reasoning_effort is not None else None
    )
    return ChatOpenAI(
        model=name,
        api_key=SecretStr(os.environ.get("OPENROUTER_API_KEY", "")),
        base_url=OPENROUTER_URL,
        temperature=temperature,
        extra_body=extra_body,
    )
