from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from core.exceptions import BaseCustomException
from core.handlers import (
    base_custom_exception_handler,
    http_exception_handler,
    unhandled_exception_handler,
)
from api.v1.api import router as router_v1
from core.config import settings
from middleware.prometheus_middleware import PrometheusMiddleware
from middleware.call_log_middleware import CallLogMiddleware
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

app = FastAPI()

# 예외 응답을 단일 포맷 {error_code, message, path} 로 통일.
# 더 구체적인 핸들러가 우선 매칭되므로 등록 순서 무관, 다만 의도 명시 차원에서 좁은→넓은 순서로 나열.
app.add_exception_handler(BaseCustomException, base_custom_exception_handler)
app.add_exception_handler(StarletteHTTPException, http_exception_handler)
app.add_exception_handler(Exception, unhandled_exception_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.CORS_ORIGINS.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(PrometheusMiddleware)
app.add_middleware(CallLogMiddleware)

app.include_router(router_v1, prefix=settings.API_V1_STR)


_METRICS_ALLOWED_IPS = {
    ip.strip() for ip in settings.METRICS_ALLOWED_IPS.split(",") if ip.strip()
}


@app.get("/metrics")
async def metrics_endpoint(request: Request) -> Response:
    """Prometheus scrape endpoint. 내부망 IP에서만 접근 허용."""
    client_host = request.client.host if request.client else None
    if client_host not in _METRICS_ALLOWED_IPS:
        raise HTTPException(status_code=404, detail="Not Found")
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)