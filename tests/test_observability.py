"""Metrics must be authenticated and avoid high-cardinality user data."""

import json

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.observability import measure_operation, metrics_bytes


def test_operation_metrics_record_real_success_and_error_without_input_labels():
    with measure_operation('mcp_tool'):
        pass
    with pytest.raises(ValueError):
        with measure_operation('rag_search'):
            raise ValueError('synthetic private input')
    metrics = metrics_bytes().decode()
    assert 'enterprise_operation_total{operation="mcp_tool",outcome="success"}' in metrics
    assert 'enterprise_operation_total{operation="rag_search",outcome="error"}' in metrics
    assert 'synthetic private input' not in metrics


def test_metrics_require_auth_and_use_route_templates(monkeypatch: pytest.MonkeyPatch) -> None:
    token = "m" * 40
    monkeypatch.setenv("AGENT_USERS_JSON", json.dumps({"metrics_test": token}))
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            assert client.get("/metrics").status_code == 401
            identifier = "sensitive-invalid-id"
            headers = {"Authorization": f"Bearer {token}"}
            client.get(f"/documents/{identifier}", headers=headers)
            response = client.get("/metrics", headers=headers)
            assert response.status_code == 200
            assert "enterprise_http_requests_total" in response.text
            assert identifier not in response.text
            assert token not in response.text
    finally:
        get_settings.cache_clear()
