from fastapi import HTTPException

from core.config import Settings
from core.security import jwt_decode
from service.redis.redis_service import save_redis_data, check_redis_data

class JwtRepository:

    def set_redis_refresh_token(self, token:str, user_id: str):
        return save_redis_data(key = token, value = user_id, exp= Settings.REFRESH_TOKEN_EXPIRE_MINUTES)

    def check_blacklist(self, token:str)->bool:
        return check_redis_data(token = token)

    def check_current_user(self, payload:dict, cur_user_id: str):
        if payload["sub"] != cur_user_id:
            raise HTTPException(403, "토큰이 현재 사용자와 맞지 않습니다.")

    def decode_jwt(self, token: str):
        return jwt_decode(token = token)