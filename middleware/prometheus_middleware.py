from starlette.middleware.base import BaseHTTPMiddleware
from prometheus_client import Counter, Histogram, Gauge, Info
import time
import psutil
import os

# --- HTTP 메트릭 ---
request_count = Counter(
    'ai_http_requests_total',
    'Total HTTP requests to AI server',
    ['method', 'endpoint', 'status']
)

request_duration = Histogram(
    'ai_http_request_duration_seconds',
    'AI HTTP request duration',
    ['method', 'endpoint'],
    buckets=[0.1, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0, 120.0]
)

active_requests = Gauge('ai_http_active_requests', 'Active requests on AI server')

# --- 프로세스 메트릭 ---
process_cpu = Gauge('ai_process_cpu_percent', 'AI process CPU usage')
process_memory_mb = Gauge('ai_process_memory_mb', 'AI process memory in MB')

# --- 서버 정보 ---
server_info = Info('ai_server', 'AI server information')
server_info.info({
    'service': 'show-gy-ai',
    'pid': str(os.getpid()),
})

current_process = psutil.Process(os.getpid())


class PrometheusMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        if request.url.path == "/metrics":
            return await call_next(request)

        active_requests.inc()

        try:
            process_cpu.set(current_process.cpu_percent())
            mem = current_process.memory_info().rss
            process_memory_mb.set(round(mem / 1024 / 1024, 2))
        except Exception:
            pass

        start_time = time.time()
        response = await call_next(request)
        duration = time.time() - start_time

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

        active_requests.dec()

        return response
