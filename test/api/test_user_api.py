import pytest
from fastapi.testclient import TestClient
from unittest.mock import MagicMock, AsyncMock
from datetime import datetime

from main import app
from api.v1.depends import get_user_service, get_current_user
from models import User
from schemas import UserResponseData, ResponseStatus

client = TestClient(app)

@pytest.fixture
def mock_user_service():
    return MagicMock()

@pytest.fixture
def mock_current_user():
    # 로그인된 사용자 Mocking
    return User(user_id="test_user", id=1, email="test@example.com")

@pytest.fixture(autouse=True)
def override_deps(mock_user_service, mock_current_user):
    app.dependency_overrides[get_user_service] = lambda: mock_user_service
    app.dependency_overrides[get_current_user] = lambda: mock_current_user
    yield
    app.dependency_overrides = {}

def test_create_user(mock_user_service):
    # Given
    user_data = {
        "user_id": "newuser",
        "user_pw": "pw123",
        "email": "new@example.com",
        "nickname": "Newbie",
        "first_name": "Gildong",
        "last_name": "Hong"
    }

    # [수정 1] Response 스키마에 맞춰 register_date 추가
    mock_user_service.create_user = AsyncMock(return_value={
        "status": "success",
        "message": "유저 회원 가입 성공",
        "data": {
            "user_id": "newuser",
            "nickname": "Newbie",
            "register_date": datetime.now() # 필수 필드!
        }
    })

    # When
    response = client.post("/api/v1/user", json=user_data)

    # Then
    assert response.status_code == 201, f"Error: {response.text}"
    mock_user_service.create_user.assert_called_once()

def test_update_user_me(mock_user_service):
    # Given
    update_data = {"nickname": "UpdatedNick"}
    # update 응답 스키마에 맞춰 데이터 설정 (UserUpdateResponseData)
    mock_user_service.update_user = AsyncMock(return_value={
        "status": "success",
        "message": "유저 데이터 업데이트 성공",
        "data": {
            "user_id": "test_user",
            "user_pw": None,
            "last_name": None,
            "first_name": None,
            "nickname": "UpdatedNick",
            "email": None
        }
    })

    # When
    response = client.patch("/api/v1/user/me", json=update_data)

    # Then
    assert response.status_code == 200, f"Error: {response.text}"
    mock_user_service.update_user.assert_called()

def test_delete_user_me(mock_user_service):
    # Give
    mock_user_service.delete_user = AsyncMock(return_value={
        "status": "success",
        "message": "유저 삭제 성공",
        "data": {
            "user_id": "test_user"
        }
    })

    # When
    response = client.delete("/api/v1/user/me")

    # Then
    assert response.status_code == 200, f"Error: {response.text}"
    mock_user_service.delete_user.assert_called_once()
