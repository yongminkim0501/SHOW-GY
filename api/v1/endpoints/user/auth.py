from fastapi import APIRouter, status, HTTPException

from service.jwt.token_generate import jwt_decode_response, new_token_generate
from service.redis.redis_service import get_refresh_redis

router = APIRouter(tags=["인증"])
@router.post("/auth",status_code=status.HTTP_200_OK)
async def refresh_access_token(refresh_token: str):
    try:
        payload = jwt_decode_response(refresh_token, expected_type="refresh")
        user_id = payload["sub"]

        stored_user_id = get_refresh_redis(refresh_token)
        if not stored_user_id or stored_user_id != user_id:
            raise HTTPException(401, "유효하지 않은 Refresh Token")

        new_access_token = new_token_generate(sub = user_id, expires_minutes=15, type="access")
        return {"access_token": new_access_token}

    except Exception as e:
        raise HTTPException(401, str(e))