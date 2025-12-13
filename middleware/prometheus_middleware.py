from starlette.middleware.base import BaseHTTPMiddleware
from prometheus_client import Counter, Histogram, Gauge
import time
import psutil
import os

request_count = Counter(
    'http_requests_total',
    'Total HTTP requests',
    ['method', 'endpoint', 'status']
)

request_duration = Histogram(
    'http_request_duration_seconds',
    'HTTP request duration',
    ['method', 'endpoint']
)

active_requests = Gauge(
    'http_active_requests',
    'Number of active requests'
)

process_cpu = Gauge('process_cpu_percent', 'Process CPU usage')
process_memory = Gauge('process_memory_bytes', 'Process memory usage')

current_process = psutil.Process(os.getpid())

class PrometheusMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        # 활성 요청 증가
        active_requests.inc()

        process_cpu.set(current_process.cpu_percent())
        process_memory.set(current_process.memory_info().rss)

        start_time = time.time()

        response = await call_next(request)

        duration = time.time() - start_time

        request_count.labels(
            method=request.method,
            endpoint=request.url.path,
            status=response.status_code
        ).inc()

        request_duration.labels(
            method=request.method,
            endpoint=request.url.path
        ).observe(duration)

        active_requests.dec()

        return response