import pytest
from unittest.mock import MagicMock, patch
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
def test_verify_token_success(mock_verify, jwt_service, mock_user_crud):
    # Given
    token = "valid_token"
    # payload는 객체 속성 접근(payload.sub)이 가능해야 함
    mock_verify.return_value = MockPayload({"sub": "testuser", "type": "access"}) 
    mock_user_crud.get_by_user_id.return_value = User(user_id="testuser")

    # When
    user = jwt_service.verify_token_and_get_user(token)

    # Then
    assert user.user_id == "testuser"

@patch("service.jwt.token_service.verify_access_token")
def test_verify_token_invalid_type(mock_verify, jwt_service):
    # Given: Access 토큰이 아닌 경우(refresh 등)
    mock_verify.return_value = MockPayload({"sub": "testuser", "type": "refresh"})

    # When & Then
    with pytest.raises(Exception) as excinfo: # HTTPException 401
        jwt_service.verify_token_and_get_user("token")
    assert excinfo.value.status_code == 401

# 2. Access Token 재발급 (Refresh Token 사용)
@patch("service.jwt.token_service.create_jwt_token")
@patch("service.jwt.token_service.verify_access_token")
def test_refresh_access_token_success(mock_verify, mock_create, jwt_service, mock_user_crud, mock_jwt_redis):
    # Given
    token = "valid_refresh_token"
    mock_verify.return_value = MockPayload({"sub": "testuser", "type": "refresh"})
    mock_jwt_redis.check_blacklist.return_value = True # 블랙리스트 아님(True가 정상)
    mock_user_crud.get_by_user_id.return_value = User(user_id="testuser")
    mock_create.return_value = "new_access_token"

    # When
    response = jwt_service.refresh_access_token(token)

    # Then
    assert response.data.access_token == "new_access_token"

@patch("service.jwt.token_service.verify_access_token")
def test_refresh_token_blacklisted(mock_verify, jwt_service, mock_jwt_redis):
    # Given: 로그아웃된(블랙리스트) 토큰
    mock_verify.return_value = MockPayload({"sub": "testuser", "type": "refresh"})
    mock_jwt_redis.check_blacklist.return_value = False # False면 로그아웃된 토큰

    # When & Then
    with pytest.raises(AlreadyLogoutToken):
        jwt_service.refresh_access_token("bad_token")

# 3. 로그아웃
def test_logout_success(jwt_service, mock_jwt_redis):
    # Given
    token = "token_to_logout"
    mock_jwt_redis.decode_jwt.return_value = {"sub": "testuser"}
    
    # When
    response = jwt_service.logout(token)

    # Then
    mock_jwt_redis.check_current_user.assert_called_once()
    mock_jwt_redis.set_redis_refresh_token.assert_called_with(token=token, user_id="testuser")
    assert response.status == "success"