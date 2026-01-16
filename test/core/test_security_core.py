import pytest
import jwt  # PyJWT
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock

# 실제 파일 경로에 맞춰 import
from core.security import (
    hash_password, 
    verify_password, 
    generate_code_user_id, 
    random_generate_code_user_id,
    create_jwt_token, 
    verify_access_token
)
from core.exceptions import UserNotFound, UnexpectedReason

# Mock 설정 (환경변수 의존성 제거)
@pytest.fixture
def mock_settings():
    with patch("core.security.settings") as mock:
        mock.SECRET_KEY = "test_secret_key"
        mock.ALGORITHM = "HS256"
        mock.ACCESS_TOKEN_EXPIRE_MINUTES = 30
        mock.REFRESH_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7
        yield mock

# 1. 비밀번호 해싱 및 검증 테스트
def test_password_hashing():
    password = "my_secure_password"
    
    # 해싱
    hashed = hash_password(password)
    assert hashed != password
    assert isinstance(hashed, str)
    
    # 검증 (맞는 비번)
    assert verify_password(password, hashed) is True
    
    # 검증 (틀린 비번)
    assert verify_password("wrong_password", hashed) is False

# 2. 코드 생성 테스트 (user_id 기반)
def test_generate_code_user_id():
    user_id = "testuser123"
    code = generate_code_user_id(user_id)
    
    # 길이가 8자리인지 확인
    assert len(code) == 8
    # 대문자로만 구성되었는지 확인
    assert code.isupper() 
    # 특수문자가 없는지 (알파벳+숫자만) 확인
    assert code.isalnum()

# 3. 랜덤 코드 생성 테스트
def test_random_generate_code_user_id():
    code1 = random_generate_code_user_id()
    code2 = random_generate_code_user_id()
    
    assert len(code1) == 8
    assert code1 != code2  # 랜덤이라 서로 달라야 함

# 4. JWT 토큰 생성 테스트
def test_create_jwt_token(mock_settings):
    user_id = "user_123"
    
    # Access Token 생성
    token = create_jwt_token(user_id, "access")
    assert isinstance(token, str)
    
    # 생성된 토큰을 직접 디코딩해서 내용 확인
    payload = jwt.decode(token, mock_settings.SECRET_KEY, algorithms=[mock_settings.ALGORITHM])
    assert payload["sub"] == user_id
    assert payload["type"] == "access"
    assert "exp" in payload

# 5. 토큰 검증 성공 테스트
def test_verify_access_token_success(mock_settings):
    user_id = "valid_user"
    # 유효한 토큰 생성
    token = create_jwt_token(user_id, "access")
    
    # 검증 함수 호출
    token_payload = verify_access_token(token)
    
    # 결과 확인 (TokenPayload 객체가 반환되어야 함)
    assert token_payload.sub == user_id

# 6. 토큰 검증 실패 테스트 (잘못된 토큰)
def test_verify_access_token_invalid(mock_settings):
    # 서명이 잘못된 토큰 생성
    fake_token = jwt.encode(
        {"sub": "hacker", "type": "access"}, 
        "wrong_secret_key", 
        algorithm="HS256"
    )
    
    # UnexpectedReason 예외가 발생하는지 확인
    with pytest.raises(UnexpectedReason):
        verify_access_token(fake_token)
