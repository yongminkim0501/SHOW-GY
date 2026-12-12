"""
DocumentProfile, 단건조회, 승인목록, 평가 엔드포인트 테스트

커버리지:
  - GET /document/{id}: 단건조회 성공/404
  - GET /document/{id}/profile: 프로파일 조회 성공/404
  - GET /document/{id}/approved-list: 승인 문서 목록 (정상/팀 없음/빈 목록)
  - POST /document/{id}/evaluate: 평가 요청 (정상/ref 자동선택/프로파일 없음)
  - PATCH /document/{id}/content: Delta 저장 성공/빈 body/문서 없음
"""
import pytest
from fastapi.testclient import TestClient
from unittest.mock import MagicMock, AsyncMock, patch
from main import app
from api.v1.depends import get_db, get_current_user
from models import Document, DocumentRelation, DocumentProfile, User

client = TestClient(app)


# --- Fixtures ---

@pytest.fixture
def mock_db():
    session = MagicMock()
    pending = []

    def _add(obj):
        pending.append(obj)

    async def _flush():
        for obj in pending:
            if getattr(obj, "id", None) is None:
                obj.id = 1

    session.add = MagicMock(side_effect=_add)
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.flush = AsyncMock(side_effect=_flush)
    session.refresh = AsyncMock()
    session.execute = AsyncMock()
    return session


@pytest.fixture
def mock_user():
    u = MagicMock(spec=User)
    u.user_id = "testbot01"
    return u


@pytest.fixture(autouse=True)
def override_deps(mock_db, mock_user):
    async def _db():
        yield mock_db

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_current_user] = lambda: mock_user

    # 권한 검증은 테스트 범위 밖 — 모든 테스트에서 허용으로 고정
    from service.document.repo.document_repo import DocumentRepository
    with patch.object(DocumentRepository, "check_document_access", new=AsyncMock(return_value=True)), \
         patch.object(DocumentRepository, "check_document_writer", new=AsyncMock(return_value=True)):
        yield

    app.dependency_overrides = {}


# --- 단건 문서 조회 ---

def test_get_document_detail_success(mock_db):
    doc = MagicMock(spec=Document)
    doc.id = 5
    doc.title = "테스트문서.pdf"
    doc.file_path = "/path/to/file.pdf"
    doc.extension = "pdf"
    doc.status = "completed"
    doc.extracted_data = {"text": "hello"}
    doc.register_date = None
    doc.source_document_id = None

    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = doc
    mock_db.execute = AsyncMock(return_value=mock_result)

    response = client.get("/api/v1/document/5")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["id"] == 5
    assert data["title"] == "테스트문서.pdf"
    assert data["status"] == "completed"


def test_get_document_detail_not_found(mock_db):
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = None
    mock_db.execute = AsyncMock(return_value=mock_result)

    response = client.get("/api/v1/document/999")
    assert response.status_code == 404


# --- 프로파일 조회 ---

def test_get_document_profile_success(mock_db):
    profile_data = {
        "version": "v1.0.0",
        "structure": {"line_count": 10},
        "tone": {"dominant_style": "격식체"},
    }
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = profile_data
    mock_db.execute = AsyncMock(return_value=mock_result)

    response = client.get("/api/v1/document/5/profile")
    assert response.status_code == 200
    assert response.json()["data"]["version"] == "v1.0.0"


def test_get_document_profile_not_found(mock_db):
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = None
    mock_db.execute = AsyncMock(return_value=mock_result)

    response = client.get("/api/v1/document/5/profile")
    assert response.status_code == 404


# --- 승인 문서 목록 ---

def test_approved_list_success(mock_db):
    # execute 1: get_team_id_by_document → team_id
    team_result = MagicMock()
    team_result.scalars.return_value.first.return_value = "TEAM01"

    # execute 2: get_approved_documents_by_team → list
    rows = [
        {"id": 10, "title": "승인문서A.pdf", "approver_id": "leader1", "register_date": "2026-04-01"},
        {"id": 8, "title": "승인문서B.pdf", "approver_id": "leader1", "register_date": "2026-03-20"},
    ]
    approved_result = MagicMock()
    approved_result.mappings.return_value.all.return_value = rows

    mock_db.execute = AsyncMock(side_effect=[team_result, approved_result])

    response = client.get("/api/v1/document/5/approved-list")
    assert response.status_code == 200
    data = response.json()
    assert len(data["data"]) == 2
    assert data["default_ref_id"] == 10  # 최신 승인 문서


def test_approved_list_no_team(mock_db):
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = None
    mock_db.execute = AsyncMock(return_value=mock_result)

    response = client.get("/api/v1/document/999/approved-list")
    assert response.status_code == 404


def test_approved_list_empty(mock_db):
    team_result = MagicMock()
    team_result.scalars.return_value.first.return_value = "TEAM01"

    approved_result = MagicMock()
    approved_result.mappings.return_value.all.return_value = []

    mock_db.execute = AsyncMock(side_effect=[team_result, approved_result])

    response = client.get("/api/v1/document/5/approved-list")
    assert response.status_code == 200
    assert response.json()["default_ref_id"] is None
    assert response.json()["data"] == []


# --- 평가 요청 ---

def test_evaluate_document_success_with_ref(mock_db):
    # execute 순서: inp_profile → ref_profile
    inp_profile = {"version": "v1.0.0", "tone": {"dominant_style": "격식체"}}
    ref_profile = {"version": "v1.0.0", "tone": {"dominant_style": "개조식"}}

    inp_result = MagicMock()
    inp_result.scalars.return_value.first.return_value = inp_profile

    ref_result = MagicMock()
    ref_result.scalars.return_value.first.return_value = ref_profile

    mock_db.execute = AsyncMock(side_effect=[inp_result, ref_result])

    response = client.post("/api/v1/document/5/evaluate", json={"ref_document_id": 10})
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["ref_document_id"] == 10
    assert data["inp_document_id"] == 5
    assert data["ref_profile"]["tone"]["dominant_style"] == "개조식"


def test_evaluate_document_auto_ref_selection(mock_db):
    # execute 순서: inp_profile → team_id → latest_approved → ref_profile
    inp_profile = {"version": "v1.0.0"}
    ref_profile = {"version": "v1.0.0"}

    inp_result = MagicMock()
    inp_result.scalars.return_value.first.return_value = inp_profile

    team_result = MagicMock()
    team_result.scalars.return_value.first.return_value = "TEAM01"

    latest = {"id": 7, "title": "latest.pdf", "approver_id": "leader1", "register_date": "2026-04-01"}
    latest_result = MagicMock()
    latest_result.mappings.return_value.first.return_value = latest

    ref_result = MagicMock()
    ref_result.scalars.return_value.first.return_value = ref_profile

    mock_db.execute = AsyncMock(side_effect=[inp_result, team_result, latest_result, ref_result])

    response = client.post("/api/v1/document/5/evaluate", json={})
    assert response.status_code == 200
    assert response.json()["data"]["ref_document_id"] == 7


def test_evaluate_document_no_inp_profile(mock_db):
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = None
    mock_db.execute = AsyncMock(return_value=mock_result)

    response = client.post("/api/v1/document/5/evaluate", json={})
    assert response.status_code == 404
    assert "프로파일" in response.json()["detail"]


def test_evaluate_no_approved_ref(mock_db):
    inp_result = MagicMock()
    inp_result.scalars.return_value.first.return_value = {"version": "v1.0.0"}

    team_result = MagicMock()
    team_result.scalars.return_value.first.return_value = "TEAM01"

    latest_result = MagicMock()
    latest_result.mappings.return_value.first.return_value = None

    mock_db.execute = AsyncMock(side_effect=[inp_result, team_result, latest_result])

    response = client.post("/api/v1/document/5/evaluate", json={})
    assert response.status_code == 404
    assert "레퍼런스" in response.json()["detail"]


# --- Delta 저장 ---

@patch("sqlalchemy.orm.attributes.flag_modified")
def test_save_content_success(mock_flag, mock_db):
    doc = MagicMock(spec=Document)
    doc.id = 5
    doc.extracted_data = {"text": "원본"}

    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = doc
    mock_db.execute = AsyncMock(return_value=mock_result)

    response = client.patch(
        "/api/v1/document/5/content",
        json={"delta_document": {"ops": [{"insert": "수정본\n"}]}}
    )
    assert response.status_code == 200
    assert doc.extracted_data["delta_document"]["ops"][0]["insert"] == "수정본\n"
    mock_db.commit.assert_called()
    mock_flag.assert_called_once()


def test_save_content_no_delta(mock_db):
    doc = MagicMock(spec=Document)
    doc.id = 5
    doc.extracted_data = {}

    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = doc
    mock_db.execute = AsyncMock(return_value=mock_result)

    response = client.patch("/api/v1/document/5/content", json={})
    assert response.status_code == 400


def test_save_content_doc_not_found(mock_db):
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = None
    mock_db.execute = AsyncMock(return_value=mock_result)

    response = client.patch("/api/v1/document/999/content", json={"delta_document": {"ops": []}})
    assert response.status_code == 404
