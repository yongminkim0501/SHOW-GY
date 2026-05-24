"""에러 응답 통합 핸들러.

3가지 예외 경로를 모두 동일한 JSON 포맷으로 정규화:
  {"error_code": "...", "message": "...", "path": "..."}

프론트(client.ts axios interceptor)는 이 포맷 하나만 알면 됨.
"""
import traceback

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from core.exceptions import BaseCustomException


def _normalized_response(
    status_code: int,
    error_code: str,
    message: str,
    path: str,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "error_code": error_code,
            "message": message,
            "path": path,
        },
    )


async def base_custom_exception_handler(request: Request, exc: BaseCustomException):
    """도메인 예외 (UserNotFound, RedisFailGetData, NotMatchTeamLeader 등)."""
    return _normalized_response(
        status_code=exc.status_code,
        error_code=exc.__class__.__name__,
        message=exc.message,
        path=request.url.path,
    )


async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    """FastAPI/Starlette HTTPException — 인증 401, 404, 권한, validation 등.
    FastAPI HTTPException 은 Starlette 의 서브클래스라 이 핸들러 하나로 둘 다 잡힘."""
    detail = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
    return _normalized_response(
        status_code=exc.status_code,
        error_code=f"HTTP{exc.status_code}",
        message=detail or "HTTP error",
        path=request.url.path,
    )


async def unhandled_exception_handler(request: Request, exc: Exception):
    """예상 못한 일반 Python 예외 — 진짜 버그. traceback 을 stdout 에 찍어 추적 가능하게."""
    print("\n" + "=" * 50)
    print(f"❌ 처리되지 않은 예외: {request.url.path}")
    traceback.print_exc()
    print("=" * 50 + "\n")
    return _normalized_response(
        status_code=500,
        error_code="UnhandledException",
        message="예상치 못한 서버 오류가 발생했습니다.",
        path=request.url.path,
    )
