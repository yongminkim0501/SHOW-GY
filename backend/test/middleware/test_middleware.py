import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from middleware.prometheus_middleware import (
    PrometheusMiddleware, 
    request_count, 
    active_requests, 
    process_cpu, 
    process_memory
)

# 1. 테스트용 가짜 앱 생성
app = FastAPI()
app.add_middleware(PrometheusMiddleware)

@app.get("/metrics-test")
def test_endpoint():
    return {"message": "ok"}

client = TestClient(app)

def test_prometheus_middleware_metrics():
    """
    요청을 보냈을 때 Prometheus 메트릭이 정상적으로 기록되는지 확인
    """
    # 1. 요청 전 상태 확인 (필요시)
    # 초기값을 0으로 가정하거나 현재 값을 가져옴
    
    # 2. 요청 보내기 (GET /metrics-test)
    response = client.get("/metrics-test")
    assert response.status_code == 200
    
    # 3. 메트릭 검증
    
    # (1) Request Count (Counter) 확인
    # 라벨: method='GET', endpoint='/metrics-test', status=200
    # .labels(...)로 특정 라벨의 메트릭을 찾고 ._value.get()으로 값을 가져옵니다.
    count_value = request_count.labels(
        method="GET", 
        endpoint="/metrics-test", 
        status=200
    )._value.get()
    
    assert count_value > 0, "요청 카운트가 증가해야 합니다."

    # (2) Active Requests (Gauge) 확인
    # 요청이 끝났으므로 활성 요청 수는 다시 0 (또는 원래 값)으로 돌아와야 함
    # 미들웨어 로직: inc() -> call_next -> dec()
    active_val = active_requests._value.get()
    # 단일 스레드 테스트이므로 요청 종료 후엔 0이어야 정상
    assert active_val == 0, "요청 종료 후 활성 요청 수는 0이어야 합니다."

    # (3) System Metrics (Gauge) 확인
    # CPU와 메모리 사용량이 기록되었는지 확인 (0보다 큰지)
    cpu_val = process_cpu._value.get()
    mem_val = process_memory._value.get()
    
    # CPU는 순간적으로 0일 수도 있으니 타입 확인 정도, 메모리는 무조건 0보다 커야 함
    assert isinstance(cpu_val, float)
    assert mem_val > 0, "메모리 사용량이 측정되어야 합니다."

def test_prometheus_middleware_404():
    """
    404 에러 발생 시에도 메트릭이 status=404로 잘 찍히는지 확인
    """
    response = client.get("/wrong-url")
    assert response.status_code == 404
    
    count_value = request_count.labels(
        method="GET", 
        endpoint="/wrong-url", 
        status=404
    )._value.get()
    
    assert count_value > 0