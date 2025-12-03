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
    def __init__(self):
        self.test = None