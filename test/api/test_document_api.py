import pytest
from fastapi.testclient import TestClient
from unittest.mock import MagicMock, patch, ANY
from main import app
from api.v1.depends import get_db
from models import Document, DocumentRelation, ApproverPreference

client = TestClient(app)

# --- Fixtures ---
@pytest.fixture
def mock_db_session():
    """SQLAlchemy Session을 Mocking"""
    session = MagicMock()
    return session

@pytest.fixture(autouse=True)
def override_get_db(mock_db_session):
    """Dependency Injection 오버라이드"""
    app.dependency_overrides[get_db] = lambda: mock_db_session
    yield
    app.dependency_overrides = {}

# --- Tests ---

# 1. 문서 업로드 테스트
@patch("api.v1.endpoints.business_router.document.document_router.run_extraction_pipeline")
@patch("builtins.open", new_callable=MagicMock) # 파일 저장 로직 Mock
def test_upload_document_success(mock_open, mock_pipeline, mock_db_session):
    # Given
    mock_file = {"file": ("test.pdf", b"file_content", "application/pdf")}
    params = {
        "team_id": "team1",
        "approver_id": "approver1",
        "creator_id": "user1"
    }
    
    # DB에 추가될 객체들 캡처 설정 (add 메서드 호출 시)
    # 실제로는 commit/refresh 등이 불리므로 return_value 설정
    mock_doc_instance = Document(id=1, title="test.pdf", status="pending")
    
    # db.refresh(new_doc) 호출 시 id가 1로 설정되도록 side_effect 등 처리하거나
    # 단순히 로직 흐름만 검증
    
    # When
    # multipart/form-data 요청
    response = client.post(
        "/api/v1/document/upload", 
        params=params, # query string
        files=mock_file
    )

    # Then
    assert response.status_code == 200
    
    # 1. DB 저장 호출 확인 (Document 1번, Relation 1번 총 2번 add)
    assert mock_db_session.add.call_count == 2
    mock_db_session.commit.assert_called()
    
    # 2. 추출 파이프라인 호출 확인
    mock_pipeline.assert_called_once() 
    
    # 3. 응답 데이터 확인 (id는 mock 객체 설정에 따라 달라질 수 있음)
    data = response.json()
    assert data["title"] == "test.pdf"
    assert data["status"] == "pending"

# 2. 문서 승인 테스트 (성공 케이스: 첫 승인)
def test_approve_document_success_new_preference(mock_db_session):
    # Given
    doc_id = 1
    approver_id = "approver1"
    
    # Mock Document (status='extracted'여야 승인 가능)
    mock_doc = MagicMock(spec=Document)
    mock_doc.id = doc_id
    mock_doc.status = "extracted"
    mock_doc.extracted_data = {"structure": {"font": "Arial"}} # 샘플 데이터
    
    # Mock Relation
    mock_rel = MagicMock(spec=DocumentRelation)
    mock_rel.approver_id = approver_id
    
    # DB Query Mocking (순서: Document 조회 -> Relation 조회 -> Preference 조회)
    # Preference는 None 리턴 (첫 승인 상황)
    mock_db_session.query.return_value.filter.return_value.first.side_effect = [
        mock_doc, 
        mock_rel, 
        None 
    ]

    # When
    response = client.post(f"/api/v1/document/approve/{doc_id}")

    # Then
    assert response.status_code == 200
    assert response.json()["status"] == "success"
    
    # 문서 상태 변경 확인
    assert mock_doc.status == "approved"
    
    # 새로운 선호도 객체 생성 및 저장 확인
    mock_db_session.add.assert_called_once() # ApproverPreference add
    mock_db_session.commit.assert_called()

# 3. 문서 승인 테스트 (실패: 상태 아님)
def test_approve_document_fail_invalid_status(mock_db_session):
    # Given
    # 상태가 pending인 문서
    mock_doc = MagicMock(spec=Document)
    mock_doc.status = "pending"
    
    mock_db_session.query.return_value.filter.return_value.first.return_value = mock_doc

    # When
    response = client.post("/api/v1/document/approve/1")

    # Then
    assert response.status_code == 400
    assert "승인 가능한 상태가 아닙니다" in response.json()["detail"]

# 4. 선호도 조회 테스트 (성공)
def test_get_preference_success(mock_db_session):
    # Given
    mock_pref = MagicMock(spec=ApproverPreference)
    mock_pref.accumulated_data = {"font": "Arial", "margin": 10}
    
    mock_db_session.query.return_value.filter.return_value.first.return_value = mock_pref

    # When
    response = client.get("/api/v1/document/preference/user1")

    # Then
    assert response.status_code == 200
    assert response.json() == {"font": "Arial", "margin": 10}

# 5. 선호도 조회 테스트 (실패: 데이터 없음)
def test_get_preference_not_found(mock_db_session):
    # Given
    mock_db_session.query.return_value.filter.return_value.first.return_value = None

    # When
    response = client.get("/api/v1/document/preference/user1")

    # Then
    assert response.status_code == 404