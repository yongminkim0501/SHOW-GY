from fastapi import HTTPException, status
from starlette.responses import JSONResponse

from core.security import verify_access_token, create_jwt_token
from schemas import RefreshAccessTokenResponseData, RefreshAccessTokenResponse, ResponseStatus, \
    UserLogoutResponse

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

    def verify_token_and_get_user(self, token: str):
        payload_dict = verify_access_token(token = token)
        if not payload_dict:
            raise self.credentials_exception

        if payload_dict.type != "access":
            raise self.credentials_exception

        user = self.user_crud.get_by_user_id(payload_dict.sub)

        if not user:
            raise self.credentials_exception

        return user

    def refresh_access_token(self, token: str):
        payload_dict = verify_access_token(token = token)

        if not self.jwt_redis.check_blacklist(token = token):
            raise HTTPException(status_code = 401, detail="이미 로그아웃 한 토큰입니다.")

        if not payload_dict:
            raise self.credentials_exception

        if payload_dict.type != "refresh":
            raise self.credentials_exception

        user = self.user_crud.get_by_user_id(payload_dict.sub)

        if not user:
            raise self.credentials_exception

        new_access_token = create_jwt_token(user_id = user.user_id, type="access")

        return RefreshAccessTokenResponse(
            status = ResponseStatus.SUCCESS,
            data = RefreshAccessTokenResponseData(
                access_token=new_access_token
            )
        )

    def logout(self, token: str):
        try:
            payload = self.jwt_redis.decode_jwt(token=token)
            self.jwt_redis.check_current_user(payload=payload, cur_user_id = payload["sub"])
            self.jwt_redis.set_redis_refresh_token(token=token, user_id = payload["sub"])

            return UserLogoutResponse(
                status = ResponseStatus.SUCCESS,
            )
        except Exception as e:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"로그아웃에 실패했습니다.{str(e)}"
            )