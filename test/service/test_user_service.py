import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from service.user.user_service import UserService
from core.exceptions import UserAlradyExistsByUserID, UserNotFound, InvalidPassword
from schemas.user_schema import UserCreate, UserUpdate
from models import User

# Fixture: UserService와 Mock CRUD 생성
@pytest.fixture
def mock_user_crud():
    return MagicMock()

@pytest.fixture
def user_service(mock_user_crud):
    return UserService(crud=mock_user_crud)

@pytest.fixture
def mock_user_create_data():
    return UserCreate(
        user_id="testuser",
        user_pw="password123",
        last_name="Hong",
        first_name="Gildong",
        email="test@example.com",
        nickname="tester"
    )

# 1. ID 중복 체크 테스트
async def test_check_id_exists(user_service, mock_user_crud):
    # Given: 이미 존재하는 ID
    mock_user_crud.get_by_user_id = AsyncMock(return_value=User(user_id="exist_id"))

    # When
    response = await user_service.check_id("exist_id")

    # Then
    assert response.message == "이미 가입되어 있는 ID 입니다."

async def test_check_id_available(user_service, mock_user_crud):
    # Given: 존재하지 않는 ID
    mock_user_crud.get_by_user_id = AsyncMock(return_value=None)

    # When
    response = await user_service.check_id("new_id")

    # Then
    assert response.message == "새로운 ID 입니다."  # Default value check

# 2. 회원가입 테스트
@patch("service.user.user_service.hash_password") # hash_password 함수 Mocking
async def test_create_user_success(mock_hash, user_service, mock_user_crud, mock_user_create_data):
    # Given
    mock_user_crud.get_by_user_id = AsyncMock(return_value=None) # 중복 ID 없음
    mock_hash.return_value = "hashed_secret_pw"
    mock_user_crud.set_user = AsyncMock()

    # When
    await user_service.create_user(mock_user_create_data)

    # Then
    mock_hash.assert_called_once_with("password123")
    mock_user_crud.set_user.assert_called_once()
    # set_user 호출 시 hashed_pw가 잘 전달되었는지 확인
    call_args = mock_user_crud.set_user.call_args
    assert call_args.kwargs['hashed_pw'] == "hashed_secret_pw"
    assert call_args.kwargs['user_data']['user_id'] == "testuser"

async def test_create_user_duplicate(user_service, mock_user_crud, mock_user_create_data):
    # Given: 이미 ID 존재
    mock_user_crud.get_by_user_id = AsyncMock(return_value=User(user_id="testuser"))

    # When & Then
    with pytest.raises(UserAlradyExistsByUserID):
        await user_service.create_user(mock_user_create_data)

# 3. 로그인 테스트
@patch("service.user.user_service.verify_password")
@patch("service.user.user_service.create_jwt_token")
async def test_login_success(mock_create_token, mock_verify, user_service, mock_user_crud):
    # Given
    mock_user = User(user_id="testuser", hashed_pw="hashed_pw", nickname="tester", register_date="2024-01-01", last_name="Hong", first_name="Gildong", email="test@example.com")
    mock_user_crud.get_by_user_id = AsyncMock(return_value=mock_user)
    mock_verify.return_value = True # 비밀번호 일치
    mock_create_token.side_effect = ["access_token_str", "refresh_token_str"] # 순서대로 반환

    # token_repository mock 설정
    user_service.token_repository = MagicMock()
    user_service.token_repository.save_token = AsyncMock()

    # response mock 설정
    mock_response = MagicMock()

    # When
    response = await user_service.login_user(mock_response, "testuser", "password123")

    # Then
    assert response.status == "success" # ResponseStatus.SUCCESS
    assert response.data.user_id == "testuser"

async def test_login_user_not_found(user_service, mock_user_crud):
    # Given: 유저 없음
    mock_user_crud.get_by_user_id = AsyncMock(return_value=None)

    # When & Then
    with pytest.raises(UserNotFound):
        await user_service.login_user(MagicMock(), "unknown", "pw")

@patch("service.user.user_service.verify_password")
async def test_login_invalid_password(mock_verify, user_service, mock_user_crud):
    # Given: 유저는 있지만 비밀번호 불일치
    mock_user_crud.get_by_user_id = AsyncMock(return_value=User(user_id="testuser", hashed_pw="hashed_pw"))
    mock_verify.return_value = False

    # When & Then
    with pytest.raises(InvalidPassword):
        await user_service.login_user(MagicMock(), "testuser", "wrong_pw")

# 4. 유저 수정 테스트
async def test_update_user_success(user_service, mock_user_crud):
    # Given
    current_user = User(user_id="testuser")
    mock_user_crud.get_by_user_id = AsyncMock(return_value=current_user)
    mock_user_crud.update_user = AsyncMock()
    update_data = UserUpdate(nickname="new_nick")

    # When
    await user_service.update_user(update_data, current_user)

    # Then
    mock_user_crud.update_user.assert_called_once()

async def test_update_user_not_found(user_service, mock_user_crud):
    # Given: 현재 세션 유저가 DB에서 조회 안됨 (삭제됨 등)
    mock_user_crud.get_by_user_id = AsyncMock(return_value=None)
    update_data = UserUpdate(nickname="new_nick")
    current_user = User(user_id="deleted_user")

    # When & Then
    with pytest.raises(UserNotFound):
        await user_service.update_user(update_data, current_user)
