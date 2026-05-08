import time
from datetime import datetime
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from service.redis.redis_dependency import redis_client

STREAM_KEY = "stream:api_calls"
MAXLEN = 1000
SKIP_PATHS = {"/metrics", "/docs", "/openapi.json", "/redoc", "/favicon.ico"}


def _extract_user_id(request: Request) -> str:
    """JWT cookie에서 user_id 추출. 인증 미들웨어 순서와 무관하게 cookie 직접 디코딩.
    서명 검증 생략 — admin 모니터링 표시용일 뿐 인증 결정에는 미사용."""
    try:
        token = request.cookies.get("access_token") or ""
        if not token:
            return ""
        import jwt
        payload = jwt.decode(token, options={"verify_signature": False})
        return str(payload.get("sub") or payload.get("user_id") or "")
    except Exception:
        return ""


def _extract_client_ip(request: Request) -> str:
    xff = request.headers.get("x-forwarded-for") or ""
    if xff:
        return xff.split(",")[0].strip()
    if request.client:
        return request.client.host
    return ""


class CallLogMiddleware(BaseHTTPMiddleware):
    """매 HTTP 요청 종료 후 Redis Stream에 1건 push (capped MAXLEN 1000).
    실패해도 사용자 응답에 영향 없도록 swallow."""

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path in SKIP_PATHS or path.startswith("/static"):
            return await call_next(request)

        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000, 2)

        try:
            entry = {
                "ts": datetime.utcnow().isoformat() + "Z",
                "method": request.method,
                "path": path,
                "query": str(request.url.query)[:200],
                "status_code": str(response.status_code),
                "duration_ms": str(duration_ms),
                "user_id": _extract_user_id(request),
                "client_ip": _extract_client_ip(request),
            }
            await redis_client.xadd(
                STREAM_KEY,
                entry,
                maxlen=MAXLEN,
                approximate=True,
            )
        except Exception:
            pass

        return response
