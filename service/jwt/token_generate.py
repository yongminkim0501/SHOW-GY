from dotenv import load_dotenv
from datetime import datetime, timedelta
import os

import jwt

load_dotenv()
SECRET_KEY = os.getenv("SECRET_KEY")
ALGORITHM = os.getenv("ALGORITHM")


def token_generate(
    sub: str,
    expires_minutes: int = 30,
):
    exp = datetime.utcnow() + timedelta(minutes=expires_minutes)
    access_token_data = {"sub": sub, "exp": exp}
    access_token = jwt.encode(access_token_data, SECRET_KEY, algorithm=ALGORITHM)
    return access_token


def refresh_token_generate(
    sub: str,
    exp,
):
    refresh_token_data = {
        "sub": sub,
        "exp": exp,
    }
    refresh_token = jwt.encode(refresh_token_data, SECRET_KEY, algorithm=ALGORITHM)
    return refresh_token


def jwt_decode_response(token):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except Exception as e:
        raise


async def decode_response(token, options={"verify_signature": True}):
    try:
        result = jwt.decode(token, options=options)
        return result
    except Exception as e:
        return e
