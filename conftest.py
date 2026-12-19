"""Fixtures shared by the backend and agent suites. Importing them here makes them visible to both."""

from backend.tests.conftest import agent_headers, app, client, handler_headers, make_app  # noqa: F401
