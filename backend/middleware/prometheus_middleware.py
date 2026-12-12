from starlette.middleware.base import BaseHTTPMiddleware
from prometheus_client import Counter, Histogram, Gauge, Info
import hashlib
import time
import psutil
import os
import logging

import jwt

from core.config import settings

logger = logging.getLogger(__name__)

# --- HTTP 메트릭 ---
request_count = Counter(
    'http_requests_total',
    'Total HTTP requests',
    ['method', 'endpoint', 'status']
)

request_duration = Histogram(
    'http_request_duration_seconds',
    'HTTP request duration',
    ['method', 'endpoint'],
    buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0, 120.0]
)

active_requests = Gauge(
    'http_active_requests',
    'Number of active requests'
)

# --- 사용자 활동 메트릭 ---
user_request_count = Counter(
    'user_requests_total',
    'Total requests per user',
    ['user_id', 'endpoint']
)

# --- 프로세스 메트릭 ---
process_cpu = Gauge('process_cpu_percent', 'Process CPU usage')
process_memory = Gauge('process_memory_bytes', 'Process memory usage in bytes')
process_memory_mb = Gauge('process_memory_mb', 'Process memory usage in MB')

# --- 서버 정보 ---
server_info = Info('backend_server', 'Backend server information')
server_info.info({
    'service': 'show-gy-backend',
    'pid': str(os.getpid()),
})

current_process = psutil.Process(os.getpid())


class PrometheusMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        # /metrics 자체는 측정하지 않음
        if request.url.path == "/metrics":
            return await call_next(request)

        active_requests.inc()

        # 프로세스 리소스 업데이트
        try:
            process_cpu.set(current_process.cpu_percent())
            mem = current_process.memory_info().rss
            process_memory.set(mem)
            process_memory_mb.set(round(mem / 1024 / 1024, 2))
        except Exception:
            pass

        start_time = time.time()

        response = await call_next(request)

        duration = time.time() - start_time

        # 경로 정규화 (path parameter 제거하여 카디널리티 관리)
        path = request.url.path
        for segment in path.split("/"):
            if segment.isdigit():
                path = path.replace(segment, "{id}")

        request_count.labels(
            method=request.method,
            endpoint=path,
            status=response.status_code
        ).inc()

        request_duration.labels(
            method=request.method,
            endpoint=path
        ).observe(duration)

        # 사용자 트래킹: JWT 서명을 검증한 후 sub를 해시해서 label로 사용
        # (서명 검증 없이 신뢰하면 스푸핑 가능, 평문 sub는 /metrics 노출 시 ID 열거 위험)
        try:
            access_token = request.cookies.get("access_token")
            if access_token:
                payload = jwt.decode(
                    access_token,
                    settings.SECRET_KEY,
                    algorithms=[settings.ALGORITHM],
                )
                sub = payload.get("sub")
                if sub:
                    hashed = hashlib.sha256(sub.encode("utf-8")).hexdigest()[:16]
                    user_request_count.labels(user_id=hashed, endpoint=path).inc()
        except jwt.InvalidTokenError:
            pass
        except Exception as exc:
            logger.debug(f"prometheus user tracking skipped: {exc}")

        active_requests.dec()

        return response
