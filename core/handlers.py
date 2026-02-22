import traceback # ✅ 추가
from fastapi import Request
from fastapi.responses import JSONResponse
from core.exceptions import BaseCustomException

async def global_exception_handler(request: Request, exc: Exception): # ✅ BaseCustomException -> Exception으로 확장
    # 1. 터미널에 에러 상세 내용 출력 (이게 있어야 범인을 잡습니다!)
    print("\n" + "="*50)
    print(f"❌ 에러 발생 경로: {request.url.path}")
    traceback.print_exc()
    print("="*50 + "\n")

    # 2. 만약 우리가 정의한 커스텀 에러라면 그대로 반환
    if isinstance(exc, BaseCustomException):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error_code": exc.__class__.__name__,
                "message": exc.message,
                "path": request.url.path
            }
        )

    # 3. 그 외 예상치 못한 일반 파이썬 에러 처리
    return JSONResponse(
        status_code=500,
        content={
            "error_code": "UnhandledException",
            "message": "예상치 못한 서버 오류가 발생했습니다.",
            "path": request.url.path
        }
    )