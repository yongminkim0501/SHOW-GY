import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from models import Base, User
from service.user.user_repository import UserCRUD
from schemas import ResponseStatus

# 1. 테스트용 인메모리 DB 설정
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

@pytest.fixture
def db_session():
    # 테이블 생성
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        # 테이블 삭제 (테스트 격리)
        Base.metadata.drop_all(bind=engine)

@pytest.fixture
def user_repo(db_session):
    return UserCRUD(db=db_session)

# --- 테스트 케이스 ---

def test_create_user(user_repo):
    # Given
    user_data = {
        "user_id": "testuser",
        "email": "test@example.com",
        "nickname": "Tester", # 닉네임 포함
        "last_name": "Hong",
        "first_name": "Gildong"
    }
    hashed_pw = "hashed_secret"

    # When
    response = user_repo.set_user(user_data, hashed_pw)

    # Then
    assert response.status == ResponseStatus.SUCCESS
    assert response.data.user_id == "testuser"
    
    # 실제 DB 조회 확인
    saved_user = user_repo.get_by_user_id("testuser")
    assert saved_user is not None
    assert saved_user.email == "test@example.com"

def test_get_by_email(user_repo):
    # Given (미리 유저 생성) - 닉네임 필드 추가
    user_repo.set_user(
        {
            "user_id": "user1", 
            "email": "findme@test.com", 
            "first_name": "A", 
            "last_name": "B",
            "nickname": "User1"  # [수정] 필수 필드 추가
        }, 
        "pw"
    )

    # When
    result = user_repo.get_by_email("findme@test.com")

    # Then
    assert result is not None
    assert result.user_id == "user1"

def test_update_user(user_repo):
    # Given - 닉네임 필드 추가
    user_repo.set_user(
        {
            "user_id": "update_target", 
            "email": "old@test.com", 
            "first_name": "Old", 
            "last_name": "Name",
            "nickname": "OldNick" # [수정] 필수 필드 추가
        }, 
        "old_pw"
    )
    current_user = user_repo.get_by_user_id("update_target")
    
    update_data = {"nickname": "NewNick", "email": "new@test.com"}

    # When
    response = user_repo.update_user(update_data, current_user)

    # Then
    assert response.status == ResponseStatus.SUCCESS
    assert response.data.nickname == "NewNick"
    
    # DB 재조회 확인
    updated_user = user_repo.get_by_user_id("update_target")
    assert updated_user.email == "new@test.com"

def test_delete_user(user_repo):
    # Given - 닉네임 필드 추가
    user_repo.set_user(
        {
            "user_id": "delete_me", 
            "email": "del@test.com", 
            "first_name": "D", 
            "last_name": "EL",
            "nickname": "DelUser" # [수정] 필수 필드 추가
        }, 
        "pw"
    )
    
    # When
    response = user_repo.delete_user("delete_me")

    # Then
    assert response.status == ResponseStatus.SUCCESS
    
    # 조회 시 없어야 함
    deleted_user = user_repo.get_by_user_id("delete_me")
    assert deleted_user is None