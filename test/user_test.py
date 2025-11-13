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
    yield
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
class TestUserAPI:
    def test_create_user_success(self):
        response = client.post("/api/v1/user", json=sample_user_data)
        print(response.json())
        assert response.status_code == 201
        data = response.json()
        assert data["user_id"] == sample_user_data["user_id"]
        assert data["nickname"] == sample_user_data["nickname"]
        assert "register_date" in data

    def test_duplicate_failure_test(self):
        client.post("/api/v1/user", json=sample_user_data)
        response = client.post("/api/v1/user", json=duplicate_user_data_user_id)

        assert response.status_code == 400
        data = response.json()
        assert "이미 등록된 회원" in data["detail"]