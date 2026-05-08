import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from service.jwt.token_service import JwtAuthService
from models import User
from core.exceptions import AlreadyLogoutToken

# Mock 객체 타입 정의 (Dict 접근 허용을 위해)
class MockPayload(dict):
    def __init__(self, *args, **kwargs):
        super(MockPayload, self).__init__(*args, **kwargs)
        self.__dict__ = self

@pytest.fixture
def mock_user_crud():
    return MagicMock()

@pytest.fixture
def mock_jwt_redis():
    return MagicMock()

@pytest.fixture
def jwt_service(mock_user_crud, mock_jwt_redis):
    return JwtAuthService(user_crud=mock_user_crud, jwt_redis=mock_jwt_redis)

# 1. 토큰 검증 및 유저 획득
@patch("service.jwt.token_service.verify_access_token")
async def test_verify_token_success(mock_verify, jwt_service, mock_user_crud):
    # Given
    token = "valid_token"
    # payload는 객체 속성 접근(payload.sub)이 가능해야 함
    mock_verify.return_value = MockPayload({"sub": "testuser", "type": "access"})
    mock_user_crud.get_by_user_id = AsyncMock(return_value=User(user_id="testuser"))

    # When
    user = await jwt_service.verify_token_and_get_user(token)

    # Then
    assert user.user_id == "testuser"

@patch("service.jwt.token_service.verify_access_token")
async def test_verify_token_invalid_type(mock_verify, jwt_service):
    # Given: Access 토큰이 아닌 경우(refresh 등)
    mock_verify.return_value = MockPayload({"sub": "testuser", "type": "refresh"})

    # When & Then
    with pytest.raises(Exception) as excinfo: # HTTPException 401
        await jwt_service.verify_token_and_get_user("token")
    assert excinfo.value.status_code == 401

# 2. Access Token 재발급 (Refresh Token 사용)
@patch("service.jwt.token_service.create_jwt_token")
@patch("service.jwt.token_service.verify_access_token")
async def test_refresh_access_token_success(mock_verify, mock_create, jwt_service, mock_user_crud, mock_jwt_redis):
    # Given
    token = "valid_refresh_token"
    mock_verify.return_value = MockPayload({"sub": "testuser", "type": "refresh"})
    mock_jwt_redis.is_valid_token = AsyncMock(return_value=True)
    mock_user_crud.get_by_user_id = AsyncMock(return_value=User(user_id="testuser"))
    mock_create.return_value = "new_access_token"

    # response mock
    mock_response = MagicMock()

    # When
    response = await jwt_service.refresh_access_token(mock_response, token)

    # Then
    assert response.status == "success"

@patch("service.jwt.token_service.verify_access_token")
async def test_refresh_token_blacklisted(mock_verify, jwt_service, mock_jwt_redis):
    # Given: 로그아웃된(블랙리스트) 토큰
    mock_verify.return_value = MockPayload({"sub": "testuser", "type": "refresh"})
    mock_jwt_redis.is_valid_token = AsyncMock(return_value=False)

    # When & Then
    from fastapi import HTTPException
    with pytest.raises(HTTPException):
        await jwt_service.refresh_access_token(MagicMock(), "bad_token")

# 3. 로그아웃
async def test_logout_success(jwt_service, mock_jwt_redis):
    # Given
    token = "token_to_logout"
    mock_jwt_redis.decode_jwt = AsyncMock(return_value={"sub": "testuser"})
    mock_jwt_redis.delete_token = AsyncMock()

    # response mock
    mock_response = MagicMock()

    # When
    response = await jwt_service.logout(mock_response, token)

    # Then
    mock_jwt_redis.delete_token.assert_called_once()
    assert response.status == "success"
