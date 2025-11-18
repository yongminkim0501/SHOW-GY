from typing import Optional

from starlette.middleware.base import BaseHTTPMiddleware
from fastapi import Request
from fastapi.responses import JSONResponse

from service.jwt.token_generate import jwt_decode_response

SKIP_PREFIXES = (
    "/api/v1/auth/login",
    "/api/v1/auth/refresh",
    "/api/v1/auth/email"
)

def _extract_bearer_token(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    parts = authorization.split()
    if len(parts) == 2 and parts[0].lower() == 'bearer':
        return parts[1]
    return None

class JWTAuthorizationMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        path = request.url.path

        if path == "/": return await call_next(request)
        if path.startswith("/docs") or path.startswith("/redoc") or path == "/openapi.json":
            return await call_next(request)
        if request.method == "OPTIONS":
            return await call_next(request)

        if path == "/api/v1/user" and request.method == "POST":
            return await call_next(request)

        if any(path.startswith(p) for p in SKIP_PREFIXES):
            return await call_next(request)

        token = _extract_bearer_token(request.headers.get("Authorization"))

        if not token:
            return JSONResponse({"detail": "missing token"}, status_code=401)
        try:
            payload = jwt_decode_response(token=token, expected_type="access")

            if not isinstance(payload, dict):
                return JSONResponse({"detail": "유효하지 않은 토큰"}, status_code=401)

            request.state.user = payload

        except Exception as e:
            return JSONResponse({"detail": str(e)}, status_code=401)

        if not isinstance(payload, dict):
            return JSONResponse({"detail":"실패"},status_code=401)
        return await call_next(request)