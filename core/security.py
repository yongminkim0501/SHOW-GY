import jwt
import uuid
import re
import hashlib
from datetime import timedelta, datetime
from fastapi import HTTPException, status
from passlib.context import CryptContext

from core.exceptions import UserNotFound, UnexpectedReason
from schemas import TokenPayload
from core.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def hash_password(password: str) -> str:
    sha256_hash = hashlib.sha256(password.encode('utf-8')).hexdigest()
    return pwd_context.hash(sha256_hash)

# 3. verify_password 함수 수정
def verify_password(password: str, hashed_password: str) -> bool:
    sha256_hash = hashlib.sha256(password.encode('utf-8')).hexdigest()
    return pwd_context.verify(sha256_hash, hashed_password)

def generate_code_user_id(user_id : str):
    generated_team_code = hash_password(user_id)
    clean_code = re.sub(r'[^A-Za-z0-9]', '', generated_team_code)
    team_code = clean_code[:8].upper()
    return team_code

def random_generate_code_user_id():
    random_uuid_string = uuid.uuid4().hex
    team_code = random_uuid_string[:8].upper()

    return team_code

def verify_access_token(token: str) -> TokenPayload | None:
    """JWT 검증. 만료/포맷 오류는 401, 그 외 예기치 못한 예외만 500.
    중요: 만료 시 401 이어야 프론트 interceptor 가 자동 refresh 흐름을 탈 수 있음.
    이전엔 전부 UnexpectedReason(500)으로 묶여서 refresh 트리거가 안 됐음."""
    try:
        payload = jwt_decode(token=token)
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="토큰이 만료되었습니다.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.InvalidTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="유효하지 않은 토큰입니다.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except Exception as e:
        raise UnexpectedReason(e=str(e))

    user_id: str = payload.get("sub")
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="토큰 페이로드가 올바르지 않습니다.",
        )
    return TokenPayload(**payload)

def jwt_decode(token:str):
    return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])

def create_jwt_token(user_id: str, type: str):
    if type == "access":
        insert_token_type = "access"
        expires_minutes = settings.ACCESS_TOKEN_EXPIRE_MINUTES

    else:
        insert_token_type = "refresh"
        expires_minutes = settings.REFRESH_TOKEN_EXPIRE_MINUTES

    return _create_token(
            data = {"sub": user_id},
            expires_delta = timedelta(minutes=expires_minutes),
            token_type = insert_token_type
    )

def _create_token(data : dict, expires_delta: timedelta, token_type:str):
    to_encode = data.copy()
    expire = datetime.utcnow() + expires_delta
    to_encode.update({"exp":expire, "type":token_type})
    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

