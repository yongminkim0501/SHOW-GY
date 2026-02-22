from fastapi import HTTPException

from core.config import settings
from core.logger import logger
from core.security import jwt_decode


class JwtRepository:
    def __init__(self, redis_client):
        self.redis_client = redis_client

    async def set_redis_refresh_token(self, token: str, user_id: str):
        exp_seconds = settings.REFRESH_TOKEN_EXPIRE_MINUTES * 60
        return await self.redis_client.save_redis_data(key=token, value=user_id, exp=exp_seconds)

    async def save_token(self, token: str, user_id: str):
        return await self.redis_client.save_refresh_redis(token=token, user_id=user_id)

    async def is_valid_token(self, token: str) -> bool:
        return await self.redis_client.check_redis_data(token=token)

    async def delete_token(self, token: str):
        return await self.redis_client.delete_refresh_redis(token=token)

    async def check_blacklist(self, token:str)->bool:
        return await self.redis_client.check_redis_data(token = token)

    async def check_current_user(self, payload:dict, cur_user_id: str):
        if not payload or "sub" not in payload:
            raise HTTPException(status_code=401, detail="유효하지 않은 토큰 페이로드입니다.")

        if payload["sub"] != cur_user_id:
            raise HTTPException(403, "토큰이 현재 사용자와 맞지 않습니다.")

    async def decode_jwt(self, token: str | bytes):
        try:
            if isinstance(token, str):
                token = token.encode("utf-8")
            return jwt_decode(token=token)
        except Exception as e:
            logger.warning("JWT decode 실패: %s", e)
            return None