import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from models import Base
from database.mariadb_session import get_db
from main import app

SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={
        "check_same_thread": False,
    },
    poolclass=StaticPool,  # 메모리 DB용 풀 설정
    echo=False
)

TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def override_get_db():
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()

client = TestClient(app)

@pytest.fixture(autouse=True)
def setup_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    app.dependency_overrides[get_db] = override_get_db
    from unittest.mock import MagicMock
    import service.redis.redis_dependency as redis_module

    mock_redis = MagicMock()
    mock_redis.setex.return_value = True
    mock_redis.get.return_value = "test"
    mock_redis.delete.return_value = 1

    original_redis = redis_module.redis_client
    redis_module.redis_client = mock_redis

    yield
    redis_module.redis_client = original_redis
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)

sample_user_data = {
    "user_id" : "test",
    "user_pw" : "test",
    "last_name" : "tes",
    "first_name" : "test",
    "nickname" : "test",
    "email" : "test@example.com"
}

duplicate_user_data_user_id = {
    "user_id" : "test",
    "user_pw" : "test1",
    "last_name" : "tes1",
    "first_name" : "test1",
    "nickname" : "test1",
    "email" : "test1@example.com"
}
sample_user_login_data = {
    "user_id" : "test",
    "user_pw" : "test"
}
sample_email = "test@example.com"
class TestUserAPI:
    def test_create_user_success(self):
        response = client.post("/api/v1/user", json=sample_user_data)
        print(response.json())
        assert response.status_code == 201
        data = response.json()
        assert data["user_id"] == sample_user_data["user_id"]
        assert data["nickname"] == sample_user_data["nickname"]
        assert "register_date" in data

    def test_duplicate_failure(self):
        client.post("/api/v1/user", json=sample_user_data)
        response = client.post("/api/v1/user", json=duplicate_user_data_user_id)

        assert response.status_code == 400
        data = response.json()
        assert "이미 등록된 회원" in data["detail"]

    def test_basic_user_login(self):
        client.post("/api/v1/user", json=sample_user_data)
        response = client.post("/api/v1/auth/login", json=sample_user_login_data)
        print("응답:", response.json())
        print("상태 코드:", response.status_code)
        assert response.status_code == 200
        data = response.json()
        assert data["user_id"] == "test"
        assert data["nickname"] == "test"

    def test_basic_user_login(self):
        client.post("/api/v1/user", json=sample_user_data)

        response = client.post("/api/v1/auth/login", json=sample_user_login_data)

        assert response.status_code == 200
        data = response.json()

        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"

        from service.jwt.token_generate import jwt_decode_response

        access_payload = jwt_decode_response(data["access_token"])
        assert access_payload["sub"] == sample_user_data["user_id"]
        assert access_payload["type"] == "access"

        refresh_payload = jwt_decode_response(data["refresh_token"])
        assert refresh_payload["sub"] == sample_user_data["user_id"]
        assert refresh_payload["type"] == "refresh"

    def test_user_delete(self):
        # 회원가입
        client.post("/api/v1/user", json=sample_user_data)

        # 로그인
        login_response = client.post("/api/v1/auth/login", json=sample_user_login_data)
        tokens = login_response.json()
        access_token = tokens["access_token"]
        refresh_token = tokens["refresh_token"]

        assert login_response.status_code == 200
        assert "access_token" in tokens
        assert "refresh_token" in tokens
        assert tokens["token_type"] == "bearer"

        from service.jwt.token_generate import jwt_decode_response

        # Access Token 검증
        access_payload = jwt_decode_response(access_token)
        assert access_payload["sub"] == "test"
        assert access_payload["type"] == "access"

        # Refresh Token 검증
        refresh_payload = jwt_decode_response(refresh_token)
        assert refresh_payload["sub"] == "test"
        assert refresh_payload["type"] == "refresh"

        # 토큰 갱신 테스트
        refresh_response = client.post(
            "/api/v1/auth/refresh",
            json={"token": refresh_token}
        )
        assert refresh_response.status_code == 200

        # 로그아웃
        logout_response = client.post(
            "/api/v1/auth/logout",
            json={"token": refresh_token},
            headers={"Authorization": f"Bearer {access_token}"}
        )
        assert logout_response.status_code == 200

    def test_update_user(self):
        # 1. 회원가입
        client.post("/api/v1/user", json=sample_user_data)

        # 2. 로그인
        login_response = client.post("/api/v1/auth/login", json=sample_user_login_data)
        tokens = login_response.json()
        access_token = tokens["access_token"]

        print("Access Token:", access_token)
        assert login_response.status_code == 200

        # 3. 사용자 정보 수정 (일부 필드만)
        update_data = {
            "nickname": "updated_nickname",
            "email": "updated@example.com"
        }

        update_response = client.patch(
            "/api/v1/user/me",
            json=update_data,
            headers={"Authorization": f"Bearer {access_token}"}
        )

        print("업데이트 응답:", update_response.json())
        assert update_response.status_code == 200

        updated_user = update_response.json()
        assert updated_user["nickname"] == "updated_nickname"

        # 4. 비밀번호 변경 테스트
        password_update = {
            "user_pw": "new_password123"
        }

        pw_update_response = client.patch(
            "/api/v1/user/me",
            json=password_update,
            headers={"Authorization": f"Bearer {access_token}"}
        )
        assert pw_update_response.status_code == 200

        # 5. 새 비밀번호로 로그인 확인
        new_login = client.post(
            "/api/v1/auth/login",
            json={"user_id": "test", "user_pw": "new_password123"}
        )
        assert new_login.status_code == 200

        # 6. 기존 비밀번호로는 로그인 실패
        old_login = client.post(
            "/api/v1/auth/login",
            json=sample_user_login_data
        )
        assert old_login.status_code == 401