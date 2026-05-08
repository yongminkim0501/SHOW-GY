import pytest
from unittest.mock import AsyncMock
from fastapi import FastAPI
from fastapi.testclient import TestClient
from middleware.call_log_middleware import CallLogMiddleware


def _build_app():
    app = FastAPI()
    app.add_middleware(CallLogMiddleware)

    @app.get("/api/v1/test")
    async def test_route():
        return {"ok": True}

    @app.get("/metrics")
    async def metrics_route():
        return "noop"

    return app


def test_logs_normal_request(monkeypatch):
    redis_mock = AsyncMock()
    monkeypatch.setattr("middleware.call_log_middleware.redis_client", redis_mock)

    app = _build_app()
    with TestClient(app) as client:
        resp = client.get("/api/v1/test")

    assert resp.status_code == 200
    redis_mock.xadd.assert_called_once()
    args, kwargs = redis_mock.xadd.call_args
    assert args[0] == "stream:api_calls"
    fields = args[1]
    assert fields["method"] == "GET"
    assert fields["path"] == "/api/v1/test"
    assert int(fields["status_code"]) == 200
    assert kwargs.get("maxlen") == 1000
    assert kwargs.get("approximate") is True


def test_skips_metrics_path(monkeypatch):
    redis_mock = AsyncMock()
    monkeypatch.setattr("middleware.call_log_middleware.redis_client", redis_mock)

    app = _build_app()
    with TestClient(app) as client:
        resp = client.get("/metrics")

    assert resp.status_code == 200
    redis_mock.xadd.assert_not_called()


def test_swallows_redis_errors(monkeypatch):
    redis_mock = AsyncMock()
    redis_mock.xadd.side_effect = RuntimeError("redis down")
    monkeypatch.setattr("middleware.call_log_middleware.redis_client", redis_mock)

    app = _build_app()
    with TestClient(app) as client:
        resp = client.get("/api/v1/test")

    # redis 실패가 사용자 응답에 영향 없어야 함
    assert resp.status_code == 200
