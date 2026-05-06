import pytest
from unittest.mock import AsyncMock
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture
def app_with_token(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "test-token-123")
    from api.v1.endpoints.admin.admin_router import router
    app = FastAPI()
    app.include_router(router, prefix="/api/v1/admin")
    return app


def test_recent_calls_requires_token(app_with_token):
    with TestClient(app_with_token) as client:
        resp = client.get("/api/v1/admin/recent-calls")
    assert resp.status_code == 401


def test_recent_calls_returns_data(app_with_token, monkeypatch):
    redis_mock = AsyncMock()
    redis_mock.xrevrange.return_value = [
        (
            "1700-0",
            {
                "method": "GET",
                "path": "/api/v1/test",
                "status_code": "200",
                "duration_ms": "12.5",
                "ts": "2026-05-06T12:00:00Z",
                "user_id": "",
                "client_ip": "127.0.0.1",
                "query": "",
            },
        ),
    ]
    monkeypatch.setattr("api.v1.endpoints.admin.admin_router.redis_client", redis_mock)

    with TestClient(app_with_token) as client:
        resp = client.get(
            "/api/v1/admin/recent-calls?limit=10",
            headers={"X-Admin-Token": "test-token-123"},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "success"
    assert len(body["data"]) == 1
    entry = body["data"][0]
    assert entry["id"] == "1700-0"
    assert entry["method"] == "GET"
    assert entry["status_code"] == "200"


def test_recent_calls_503_when_no_admin_token_env(monkeypatch):
    monkeypatch.delenv("ADMIN_TOKEN", raising=False)
    from api.v1.endpoints.admin.admin_router import router
    app = FastAPI()
    app.include_router(router, prefix="/api/v1/admin")
    with TestClient(app) as client:
        resp = client.get(
            "/api/v1/admin/recent-calls",
            headers={"X-Admin-Token": "anything"},
        )
    assert resp.status_code == 503
