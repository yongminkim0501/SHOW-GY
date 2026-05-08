import pytest
from fastapi.testclient import TestClient
from unittest.mock import MagicMock, AsyncMock, patch
from main import app
from api.v1.depends import get_db, get_current_user, get_team_service
from models import Document, DocumentRelation, ApproverPreference, User

client = TestClient(app)

# --- Fixtures ---
@pytest.fixture
def mock_db_session():
    """AsyncSession을 Mocking"""
    session = MagicMock()
    pending_objects = []

    def _add(obj):
        pending_objects.append(obj)

    async def _flush():
        # flush 시 id가 없는 객체에 id 할당 (SQLAlchemy 동작 모사)
        for obj in pending_objects:
            if getattr(obj, "id", None) is None:
                obj.id = 1

    async def _refresh(obj):
        if getattr(obj, "id", None) is None:
            obj.id = 1

    session.add = MagicMock(side_effect=_add)
    session.commit = AsyncMock(return_value=None)
    session.rollback = AsyncMock(return_value=None)
    session.flush = AsyncMock(side_effect=_flush)
    session.refresh = AsyncMock(side_effect=_refresh)
    session.execute = AsyncMock()
    return session

@pytest.fixture
def mock_user():
    u = MagicMock(spec=User)
    u.user_id = "approver1"
    return u

@pytest.fixture(autouse=True)
def override_get_db(mock_db_session, mock_user):
    async def _db():
        yield mock_db_session

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_current_user] = lambda: mock_user
    yield
    app.dependency_overrides = {}

# --- Tests ---

# 1. 문서 업로드 테스트
@patch("api.v1.endpoints.business_router.document.document_router.run_extraction_pipeline", new_callable=AsyncMock)
@patch("api.v1.endpoints.business_router.document.document_router.get_user_draft_upload_path")
def test_upload_document_success(mock_get_path, mock_pipeline, mock_db_session, mock_user, tmp_path):
    # Given
    save_path = tmp_path / "teams" / "team1" / "members" / "approver1" / "drafts" / "abc123_test.pdf"
    save_path.parent.mkdir(parents=True, exist_ok=True)
    mock_get_path.return_value = (save_path, str(save_path))

    mock_file = {"file": ("test.pdf", b"file_content", "application/pdf")}

    # team_service mock
    mock_team_service = MagicMock()
    mock_team = MagicMock()
    mock_team.team_id = "team1"
    mock_team_service.get_team_code_by_team_name = AsyncMock(return_value=mock_team)
    mock_team_service.get_leader_id_by_team_code = AsyncMock(return_value="approver1")
    app.dependency_overrides[get_team_service] = lambda: mock_team_service

    # When
    response = client.post(
        "/api/v1/document/upload",
        params={"team_name": "test_team"},
        files=mock_file
    )

    # Then
    assert response.status_code == 200

    # DB 저장 호출 확인 (Document 1번, Relation 1번 총 2번 add)
    assert mock_db_session.add.call_count == 2
    assert mock_db_session.commit.await_count >= 1

    # 추출 파이프라인 호출 확인
    mock_pipeline.assert_called_once()

    # 응답 데이터 확인
    data = response.json()
    assert data["title"] == "test.pdf"
    assert data["status"] == "pending"

# 2. 문서 승인 테스트 (성공 케이스: 첫 승인)
def test_approve_document_success_new_preference(mock_db_session, mock_user):
    # Given
    doc_id = 1

    # Mock Document (status='completed'여야 승인 가능)
    mock_doc = MagicMock(spec=Document)
    mock_doc.id = doc_id
    mock_doc.status = "completed"
    mock_doc.extracted_data = {"structure": {"font": "Arial"}}

    # Mock Relation
    mock_rel = MagicMock(spec=DocumentRelation)
    mock_rel.approver_id = "approver1"

    # Mock execute results in order:
    # Document -> Relation -> Preference -> DocumentProfile
    mock_result_doc = MagicMock()
    mock_result_doc.scalars.return_value.first.return_value = mock_doc

    mock_result_rel = MagicMock()
    mock_result_rel.scalars.return_value.first.return_value = mock_rel

    mock_result_pref = MagicMock()
    mock_result_pref.scalars.return_value.first.return_value = None  # 첫 승인

    mock_result_profile = MagicMock()
    mock_result_profile.scalars.return_value.first.return_value = None  # 프로파일 없음

    mock_db_session.execute = AsyncMock(
        side_effect=[mock_result_doc, mock_result_rel, mock_result_pref, mock_result_profile]
    )

    # When
    response = client.post(f"/api/v1/document/approve/{doc_id}")

    # Then
    assert response.status_code == 200
    assert response.json()["status"] == "success"

    # 문서 상태 변경 확인
    assert mock_doc.status == "approved"

    # 새로운 선호도 객체 생성 및 저장 확인
    mock_db_session.add.assert_called_once()  # ApproverPreference add
    mock_db_session.commit.assert_called()

# 3. 문서 승인 테스트 (실패: 상태 아님)
def test_approve_document_fail_invalid_status(mock_db_session):
    # Given
    # 상태가 pending인 문서
    mock_doc = MagicMock(spec=Document)
    mock_doc.status = "pending"

    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = mock_doc

    mock_db_session.execute = AsyncMock(return_value=mock_result)

    # When
    response = client.post("/api/v1/document/approve/1")

    # Then
    assert response.status_code == 400
    assert "승인 가능한 상태가 아닙니다" in response.json()["detail"]

# 4. 선호도 조회 테스트 (성공)
def test_get_preference_success(mock_db_session, mock_user):
    # Given: mock_user.user_id = "approver1" 이므로 같은 ID로 조회
    mock_pref = MagicMock(spec=ApproverPreference)
    mock_pref.accumulated_data = {"font": "Arial", "margin": 10}

    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = mock_pref

    mock_db_session.execute = AsyncMock(return_value=mock_result)

    # When: user_id와 approver_id 일치해야 403이 아님
    response = client.get("/api/v1/document/preference/approver1")

    # Then
    assert response.status_code == 200
    assert response.json() == {"font": "Arial", "margin": 10}

# 5. 선호도 조회 테스트 (실패: 데이터 없음)
def test_get_preference_not_found(mock_db_session, mock_user):
    # Given
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = None

    mock_db_session.execute = AsyncMock(return_value=mock_result)

    # When: user_id와 approver_id 일치해야 403이 아님
    response = client.get("/api/v1/document/preference/approver1")

    # Then
    assert response.status_code == 404
