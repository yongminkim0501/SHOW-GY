from fastapi import FastAPI
from fastapi.testclient import TestClient


def test_routing_snapshot_shape():
    from api.v1.endpoints.admin_router import router
    app = FastAPI()
    app.include_router(router, prefix="/api/v1/admin")
    with TestClient(app) as client:
        resp = client.get("/api/v1/admin/routing-snapshot")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "success"
    data = body["data"]

    # routing: task → {backend, model}
    assert "routing" in data
    assert "default_fast" in data["routing"]
    rf = data["routing"]["default_fast"]
    assert "backend" in rf and "model" in rf

    # env: 환경 요약
    assert "env" in data
    assert "LLM_PROVIDER" in data["env"]
    assert "MODEL_BACKEND_DEFAULT" in data["env"]

    # API 키는 boolean(존재여부)으로만 노출, 실키 노출 금지
    assert isinstance(data["env"]["has_groq_key"], bool)
    assert isinstance(data["env"]["has_openai_key"], bool)
    assert isinstance(data["env"]["has_google_key"], bool)
    assert isinstance(data["env"]["has_anthropic_key"], bool)
