"""
/metrics 엔드포인트 접근 제어 테스트.
"""
from fastapi.testclient import TestClient

from main import app
import main as main_module


def test_metrics_allowed_when_client_in_allowlist():
    """TestClient의 기본 host('testclient')가 허용 리스트에 있으면 200."""
    original = main_module._METRICS_ALLOWED_IPS
    try:
        main_module._METRICS_ALLOWED_IPS = {"testclient"}
        client = TestClient(app)
        response = client.get("/metrics")
        assert response.status_code == 200
        assert "http_requests_total" in response.text or "process_cpu_percent" in response.text
    finally:
        main_module._METRICS_ALLOWED_IPS = original


def test_metrics_denied_from_non_allowed_ip():
    """client host가 허용 리스트에 없으면 404."""
    original = main_module._METRICS_ALLOWED_IPS
    try:
        main_module._METRICS_ALLOWED_IPS = {"10.0.0.1"}
        client = TestClient(app)
        response = client.get("/metrics")
        assert response.status_code == 404
    finally:
        main_module._METRICS_ALLOWED_IPS = original
