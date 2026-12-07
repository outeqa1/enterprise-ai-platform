"""Isolate authentication in tests that focus on unrelated API behavior."""

import pytest


@pytest.fixture(autouse=True)
def auth_for_stateless_tests(request):
    if request.node.path.name not in {"test_chat.py", "test_nlp.py", "test_classification.py", "test_rag.py"}:
        yield
        return
    from app.agents.auth import authenticate
    from app.main import app
    app.dependency_overrides[authenticate] = lambda: "test_owner"
    try:
        yield
    finally:
        app.dependency_overrides.pop(authenticate, None)
