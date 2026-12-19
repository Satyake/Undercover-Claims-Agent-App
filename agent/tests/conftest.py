"""Agent tests run against the real backend app, through a test client. The model is a scripted stub."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from agent import connection
from backend.tests.conftest import TEST_KEY


class ScriptedModel(BaseChatModel):
    """Plays back a fixed list of replies, each an AIMessage that may call tools."""

    replies: list[AIMessage]
    calls: int = 0

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Any, **kwargs: Any) -> ScriptedModel:  # type: ignore[override]
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        reply = self.replies[min(self.calls, len(self.replies) - 1)]
        self.calls += 1
        return ChatResult(generations=[ChatGeneration(message=reply)])


class FailingModel(BaseChatModel):
    @property
    def _llm_type(self) -> str:
        return "failing"

    def bind_tools(self, tools: Any, **kwargs: Any) -> FailingModel:  # type: ignore[override]
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        raise RuntimeError("model unavailable in test")


def tool_call(name: str, args: dict[str, Any], call_id: str) -> dict[str, Any]:
    return {"name": name, "args": args, "id": call_id, "type": "tool_call"}


@pytest.fixture(autouse=True)
def no_real_model(monkeypatch: pytest.MonkeyPatch) -> None:
    """Any test that reaches the default model fails here, instead of calling OpenRouter."""

    def refuse() -> BaseChatModel:
        raise AssertionError("A test reached the real model. Pass a stub model to run_claim.")

    monkeypatch.setattr("agent.worker.check_llm", refuse)
    monkeypatch.setattr("agent.worker.default_model", refuse)


@pytest.fixture
def backend(make_app, monkeypatch) -> Iterator[TestClient]:  # type: ignore[no-untyped-def]
    monkeypatch.setenv("UNDERCOVER_API_KEY", TEST_KEY)
    with TestClient(make_app()) as test_client:
        connection.set_client(test_client)
        yield test_client
    connection.set_client(None)


@pytest.fixture
def scripted():  # type: ignore[no-untyped-def]
    def build(*replies: AIMessage) -> ScriptedModel:
        return ScriptedModel(replies=list(replies))

    return build
