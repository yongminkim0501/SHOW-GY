import traceback

from fastapi import HTTPException, status, Response

from core.exceptions import UserLogoutFail
from core.logger import logger
from core.security import create_jwt_token, verify_access_token
from schemas.schema_base import ResponseStatus
from schemas import (
    RefreshAccessTokenResponse,
    RefreshAccessTokenResponseData,
    UserLogoutResponse,
)
from service.jwt.token_redis_repository import JwtRepository
from service.user.user_repository import UserCRUD

class JwtAuthService:
    def __init__(self, user_crud: UserCRUD, jwt_redis: JwtRepository):
        self.user_crud = user_crud
        self.credentials_exception = HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="자격 증명을 검증할 수 없습니다.",
            headers={"WWW-Authenticate": "Bearer"},
        )
        self.jwt_redis = jwt_redis

    async def verify_token_and_get_user(self, token: str):
        payload_dict = verify_access_token(token=token)
        if not payload_dict:
            raise self.credentials_exception

        if payload_dict.type != "access":
            raise self.credentials_exception

        user = await self.user_crud.get_by_user_id(payload_dict.sub)

        if not user:
            raise self.credentials_exception

        return user

    async def refresh_access_token(self, response: Response, token: str):  # response 인자 추가
        if not token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="refresh_token 쿠키가 없습니다.",
            )
        payload_dict = verify_access_token(token=token)

        if not await self.jwt_redis.is_valid_token(token):
            raise HTTPException(status_code=401, detail="유효하지 않거나 로그아웃된 세션입니다.")

        if not payload_dict or payload_dict.type != "refresh":
            raise self.credentials_exception

        user = await self.user_crud.get_by_user_id(payload_dict.sub)
        if not user:
            raise self.credentials_exception

        new_access_token = create_jwt_token(user_id=user.user_id, type="access")

        from core.config import settings as _settings
        _secure = _settings.ENV == "production"
        _cookie_kwargs = {"domain": ".show-gy.com"} if _secure else {}
        response.set_cookie(
            key="access_token",
            value=new_access_token,
            httponly=True,
            secure=_secure,
            samesite="lax",
            max_age=_settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            **_cookie_kwargs,
        )
        return RefreshAccessTokenResponse(
            status=ResponseStatus.SUCCESS,
            data=None
        )

    async def logout(self, response: Response, token: str):
        try:
            payload = await self.jwt_redis.decode_jwt(token=token)
            if not payload:
                raise self.credentials_exception

            await self.jwt_redis.delete_token(token=token)

            # 브라우저 쿠키 삭제 — set_cookie 시 박은 domain 과 일치해야 실제 삭제됨.
            # 운영에서 .show-gy.com 으로 박았으므로 delete 시에도 같은 domain 지정 필요.
            # 안 그러면 응답 호스트(api.show-gy.com) 쿠키만 시도하고 부모 도메인 쿠키는 살아남아 자동 재로그인.
            from core.config import settings as _settings
            _cookie_kwargs = {"domain": ".show-gy.com"} if _settings.ENV == "production" else {}
            response.delete_cookie(key="access_token", **_cookie_kwargs)
            response.delete_cookie(key="refresh_token", **_cookie_kwargs)

            return UserLogoutResponse(status=ResponseStatus.SUCCESS)

        except HTTPException:
            raise
        except Exception as e:
            logger.error("LOGOUT ERROR: %s\n%s", e, traceback.format_exc())
            raise UserLogoutFail(detail=str(e) if str(e) else "Internal Server Error")