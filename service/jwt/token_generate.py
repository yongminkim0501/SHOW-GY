import os
from typing import Literal

import jwt
from dotenv import load_dotenv
from datetime import datetime, timedelta
from starlette.responses import JSONResponse
from fastapi import HTTPException, status

from service.redis.redis_service import get_refresh_redis

load_dotenv()
SECRET_KEY = os.getenv("SECRET_KEY")
ALGORITHM = os.getenv("ALGORITHM")

def new_token_generate(
    sub: str,
    expires_minutes: int,
    type: Literal["access", "refresh"]
):
    token_data = {
        "sub": sub,
        "type" : type,
        "exp": datetime.utcnow() + timedelta(minutes=expires_minutes)
    }
    return jwt.encode(token_data, SECRET_KEY, algorithm=ALGORITHM)

def jwt_decode_response(token: str, expected_type: str = None):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        if expected_type and payload.get("type") not in expected_type:
            raise jwt.InvalidTokenError(f"토큰 타입이 {expected_type}이 아님")
        return payload

    except jwt.ExpiredSignatureError:
        raise Exception("토큰이 만료되었습니다")
    except jwt.InvalidTokenError as e:
        raise Exception(f"유효하지 않은 토큰입니다: {str(e)}")
    except Exception as e:
        raise Exception(f"토큰 검증 실패: {str(e)}")

def refresh_access_token_generate(token: str):
    try:
        payload = jwt_decode_response(token, expected_type="refresh")
        user_id = payload["sub"]

        stored_user_id = get_refresh_redis(token)
        if not stored_user_id or stored_user_id != user_id:
            raise HTTPException(
                status_code = 401,
                detail = "유효하지 않은 refresh Token"
            )
        new_access_token = new_token_generate(sub=user_id, expires_minutes=15, type="access")
        return JSONResponse(
            status_code = status.HTTP_200_OK,
            content={
                "success": True,
                "access_token": new_access_token
            }
        )
    except Exception as e:
        raise HTTPException(
            status_code = 401,
            detail = f"Error : {str(e)}"
        )