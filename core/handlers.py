from fastapi import Request
from fastapi.responses import JSONResponse

from core.exceptions import BaseCustomException

async def global_exception_handler(request: Request, exc: BaseCustomException)->JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error_code": exc.__class__.__name__,
            "message": exc.message,
            "path": request.url.path
        }
    )