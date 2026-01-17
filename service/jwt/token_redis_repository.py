from fastapi import HTTPException

from core.config import settings
from core.security import jwt_decode


class JwtRepository:
    def __init__(self, redis_client):
        self.redis_client = redis_client

    async def set_redis_refresh_token(self, token:str, user_id: str):
        return await self.redis_client.save_redis_data(key = token, value = user_id, exp= settings.REFRESH_TOKEN_EXPIRE_MINUTES)

    async def check_blacklist(self, token:str)->bool:
        return await self.redis_client.check_redis_data(token = token)

    def check_current_user(self, payload:dict, cur_user_id: str):
        if payload["sub"] != cur_user_id:
            raise HTTPException(403, "토큰이 현재 사용자와 맞지 않습니다.")

    def decode_jwt(self, token: str):
        return jwt_decode(token = token)