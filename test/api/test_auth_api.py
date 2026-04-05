import pytest
from fastapi.testclient import TestClient
from unittest.mock import MagicMock, AsyncMock
from datetime import datetime

# main.py가 있는 루트 경로 인식
from main import app
from api.v1.depends import get_user_service, get_JwtAuthService
# 스키마 임포트 (경로 주의)
from schemas import UserLoginResponse, UserLoginResponseData, ResponseStatus, UserIDCheckResponse

client = TestClient(app)

@pytest.fixture
def mock_user_service():
    return MagicMock()

@pytest.fixture
def mock_jwt_service():
    return MagicMock()

@pytest.fixture(autouse=True)
def override_dependencies(mock_user_service, mock_jwt_service):
    app.dependency_overrides[get_user_service] = lambda: mock_user_service
    app.dependency_overrides[get_JwtAuthService] = lambda: mock_jwt_service
    yield
    app.dependency_overrides = {}

def test_login_success(mock_user_service):
    # Given
    # 현재 UserLoginResponseData에는 access_token/refresh_token/token_type 필드가 없음
    # 로그인 시 토큰은 쿠키로 설정되고, 응답 본문에는 사용자 정보만 포함됨
    response_data = UserLoginResponseData(
        user_id="testuser",
        nickname="tester",
        last_name="Hong",
        first_name="Gildong",
        email="test@example.com",
        register_date=datetime.now(),
    )

    mock_response = UserLoginResponse(
        status=ResponseStatus.SUCCESS,
        data=response_data
    )

    # 서비스가 위에서 만든 완벽한 객체를 리턴하도록 설정 (AsyncMock 사용)
    mock_user_service.login_user = AsyncMock(return_value=mock_response)

    # When
    payload = {"username": "testuser", "password": "password123"}
    response = client.post("/api/v1/auth/login", data=payload)

    # Then
    assert response.status_code == 200, f"Error Message: {response.text}"
    data = response.json()
    # access_token은 이제 쿠키로 전달되므로 응답 body에서 사용자 정보를 확인
    assert data["data"]["user_id"] == "testuser"

def test_check_user_id(mock_user_service):
    # Given
    mock_response = UserIDCheckResponse(message="새로운 ID 입니다.")
    mock_user_service.check_id = AsyncMock(return_value=mock_response)

    # When
    response = client.post("/api/v1/auth/checking_user_id", json={"user_id": "newuser"})

    # Then
    assert response.status_code == 200
    assert response.json()["message"] == "새로운 ID 입니다."

def test_refresh_token_success(mock_jwt_service):
    # Given
    # RefreshToken 응답 스키마 구조에 맞춰 Mock 생성 (딕셔너리 예시)
    mock_jwt_service.refresh_access_token = AsyncMock(return_value={
        "status": "success",
        "data": {"access_token": "new_access_token"}
    })

    # When
    headers = {"Authorization": "Bearer valid_refresh_token"}
    response = client.post("/api/v1/auth/refresh", headers=headers)

    # Then
    assert response.status_code == 200
