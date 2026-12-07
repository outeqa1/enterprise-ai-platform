"""Authentication and request-limit behavior."""

import json

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.security import RequestLimiter
from uuid import uuid4


def test_limiter_isolated_by_owner_and_expires() -> None:
    limiter = RequestLimiter()
    limiter.check("alice", 2, now=10)
    limiter.check("alice", 2, now=11)
    limiter.check("bob", 2, now=11)
    with pytest.raises(HTTPException) as error:
        limiter.check("alice", 2, now=12)
    assert error.value.status_code == 429
    assert error.value.headers["Retry-After"]
    limiter.check("alice", 2, now=70)


def test_api_rejects_missing_and_invalid_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    token = "a" * 40
    monkeypatch.setenv("AGENT_USERS_JSON", json.dumps({"security_test": token}))
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            assert client.get("/health").status_code == 200
            for path, payload in (("/chat", {"message": "Hello"}), ("/classification", {"text": "Invoice"}), ("/nlp/embeddings", {"text": "Hello"})):
                assert client.post(path, json=payload).status_code == 401
                assert client.post(path, json=payload, headers={"Authorization": "Bearer invalid"}).status_code == 401
    finally:
        get_settings.cache_clear()


def test_authenticated_rate_limit_returns_retry_after(monkeypatch: pytest.MonkeyPatch) -> None:
    owner = "limit_" + uuid4().hex
    token = "z" * 40
    monkeypatch.setenv("AGENT_USERS_JSON", json.dumps({owner: token}))
    monkeypatch.setenv("REQUEST_LIMIT_PER_MINUTE", "1")
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            headers = {"Authorization": f"Bearer {token}"}
            assert client.post("/chat", json={"message": ""}, headers=headers).status_code == 422
            response = client.post("/chat", json={"message": ""}, headers=headers)
            assert response.status_code == 429
            assert int(response.headers["Retry-After"]) > 0
    finally:
        get_settings.cache_clear()


def test_cookie_session_login_csrf_logout_and_expiry(monkeypatch):
    from app.agents import sessions
    token = 's' * 40
    monkeypatch.setenv('AGENT_USERS_JSON', json.dumps({'session_test': token}))
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            login = client.post('/auth/login', headers={'Authorization': f'Bearer {token}'})
            assert login.status_code == 200
            assert 'HttpOnly' in login.headers['set-cookie'] and 'SameSite=strict' in login.headers['set-cookie']
            assert client.get('/auth/session').status_code == 200
            assert client.post('/auth/logout', headers={'Origin': 'https://evil.example'}).status_code == 403
            assert client.post('/auth/logout').status_code == 204
            assert client.get('/auth/session').status_code == 401
            assert client.post('/auth/login', headers={'Authorization': f'Bearer {token}'}).status_code == 200
            monkeypatch.setattr(sessions, 'monotonic', lambda: float('inf'))
            assert client.get('/auth/session').status_code == 401
    finally:
        get_settings.cache_clear()
