import traceback

from fastapi import HTTPException, status, Response

from core.exceptions import AlreadyLogoutToken, UserLogoutFail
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
        payload_dict = verify_access_token(token=token)

        if not await self.jwt_redis.check_blacklist(token=token):
            raise AlreadyLogoutToken()

        if not payload_dict or payload_dict.type != "refresh":
            raise self.credentials_exception

        user = await self.user_crud.get_by_user_id(payload_dict.sub)
        if not user:
            raise self.credentials_exception

        new_access_token = create_jwt_token(user_id=user.user_id, type="access")

        response.set_cookie(
            key="access_token",
            value=new_access_token,
            httponly=True,
            secure=True,
            samesite="lax",
        )
        return RefreshAccessTokenResponse(
            status=ResponseStatus.SUCCESS,
            data=None
        )
    async def logout(self, response: Response, token: str):
        try:
            payload = await self.jwt_redis.decode_jwt(token=token)
            if not payload or "sub" not in payload:
                raise self.credentials_exception

            user_id = payload.get("sub")
            await self.jwt_redis.check_current_user(payload=payload, cur_user_id=user_id)
            await self.jwt_redis.set_redis_refresh_token(token=token, user_id=user_id)

            response.delete_cookie(key="access_token")
            response.delete_cookie(key="refresh_token")

            return UserLogoutResponse(status=ResponseStatus.SUCCESS)

        except HTTPException:
            raise
        except Exception as e:
            print(f"LOGOUT ERROR: {e}")
            traceback.print_exc()
            raise UserLogoutFail(detail=str(e) if str(e) else "Internal Server Error")