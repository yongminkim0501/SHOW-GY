"""
문서 API 엔드포인트 검증: 업로드, 휴지통, start-editing, status.
sentence_transformers 등 무거운 의존성을 mock 해서 app 로드 후 TestClient로 호출한다.
"""
import sys
from pathlib import Path
from unittest.mock import MagicMock, AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

# app 로드 전에 무거운 모듈 mock (document_router -> extraction -> embedding_service, vector_repo)
sys.modules["sentence_transformers"] = MagicMock()
sys.modules["faiss"] = MagicMock()
sys.modules["numpy"] = MagicMock()

from main import app
from api.v1.depends import get_db, get_document_service, get_current_user
from models import User
from schemas.document_schema import DocumentTrashResponse, DocumentStatus


client = TestClient(app)


# --- Fixtures ---


@pytest.fixture
def mock_db_session():
    """AsyncSession 형태의 mock. commit/refresh 후 new_doc.id 설정."""
    session = MagicMock()
    session.add = MagicMock()
    session.commit = AsyncMock(return_value=None)
    session.rollback = AsyncMock(return_value=None)

    async def refresh(obj):
        if getattr(obj, "id", None) is None:
            obj.id = 1

    session.refresh = AsyncMock(side_effect=refresh)
    session.execute = AsyncMock()  # approve 등에서 사용, 필요 시 반환값 설정
    return session


@pytest.fixture
def override_get_db(mock_db_session):
    async def _db():
        yield mock_db_session

    app.dependency_overrides[get_db] = _db
    yield
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def mock_user():
    u = MagicMock(spec=User)
    u.user_id = "test_creator"
    return u


@pytest.fixture
def mock_document_service():
    svc = MagicMock()
    svc.move_to_trash = AsyncMock(
        return_value=DocumentTrashResponse(status="success", document_id="1")
    )
    svc.start_editing = AsyncMock(return_value=None)
    svc.release_editing = AsyncMock(return_value=None)
    return svc


def _override_document_and_user(mock_document_service, mock_user):
    app.dependency_overrides[get_document_service] = lambda: mock_document_service
    app.dependency_overrides[get_current_user] = lambda: mock_user


@pytest.fixture
def override_document_endpoints(mock_document_service, mock_user):
    _override_document_and_user(mock_document_service, mock_user)
    yield
    app.dependency_overrides.pop(get_document_service, None)
    app.dependency_overrides.pop(get_current_user, None)


# --- Upload (문서 저장) ---


@patch("api.v1.endpoints.business_router.document.document_router.run_extraction_pipeline", new_callable=AsyncMock)
@patch("api.v1.endpoints.business_router.document.document_router.get_pending_upload_path")
def test_upload_document_success(mock_get_pending, mock_pipeline, mock_db_session, tmp_path, override_get_db):
    """POST /document/upload: 파일이 pending 경로에 저장되고 Document/Relation이 DB에 추가된다."""
    save_path = tmp_path / "teams" / "team1" / "pending" / "abc123_report.pdf"
    save_path.parent.mkdir(parents=True, exist_ok=True)
    mock_get_pending.return_value = (save_path, str(save_path))

    files = {"file": ("report.pdf", b"pdf content here", "application/pdf")}
    params = {"team_id": "team1", "approver_id": "approver1", "creator_id": "user1"}

    response = client.post("/api/v1/document/upload", params=params, files=files)

    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "report.pdf"
    assert data["status"] == DocumentStatus.PENDING
    assert data["file_path"] == str(save_path)

    assert save_path.exists()
    assert save_path.read_bytes() == b"pdf content here"

    assert mock_db_session.add.call_count >= 2  # Document + DocumentRelation
    mock_pipeline.assert_called_once()


@patch("api.v1.endpoints.business_router.document.document_router.run_extraction_pipeline", new_callable=AsyncMock)
@patch("api.v1.endpoints.business_router.document.document_router.get_pending_upload_path")
def test_upload_document_validation_error(mock_get_pending, mock_pipeline, override_get_db):
    """업로드 시 필수 파라미터 없으면 422."""
    mock_get_pending.return_value = (Path("/tmp/x.pdf"), "/tmp/x.pdf")

    response = client.post(
        "/api/v1/document/upload",
        params={"team_id": "team1"},  # approver_id, creator_id, file 누락
    )

    assert response.status_code == 422


# --- 휴지통 이동 ---


def test_move_to_trash_success(override_document_endpoints, mock_document_service):
    """PATCH /document/{id}/trash: 200 + document_id 반환."""
    response = client.patch(
        "/api/v1/document/document/1/trash",
        headers={"Authorization": "Bearer fake-token"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data.get("document_id") == "1"
    mock_document_service.move_to_trash.assert_called_once_with(
        document_id="1", user_id="test_creator"
    )


def test_move_to_trash_unauthorized_without_token(mock_document_service, mock_user):
    """휴지통 이동은 인증 필요. 토큰 없으면 401."""
    app.dependency_overrides[get_document_service] = lambda: mock_document_service
    app.dependency_overrides[get_current_user] = lambda: mock_user
    try:
        # get_current_user가 Bearer 토큰을 요구하므로, 오버라이드 없이 호출하면 401
        app.dependency_overrides.pop(get_current_user, None)
        response = client.patch("/api/v1/document/document/1/trash")
        assert response.status_code == 401
    finally:
        app.dependency_overrides.pop(get_document_service, None)
        app.dependency_overrides.pop(get_current_user, None)


# --- 편집 시작 (start-editing) ---


def test_start_editing_success(override_document_endpoints, mock_document_service):
    """PATCH /document/{id}/start-editing: 200 + 메시지."""
    response = client.patch(
        "/api/v1/document/document/99/start-editing",
        headers={"Authorization": "Bearer fake-token"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data.get("status") == "success"
    assert "편집 중" in data.get("message", "")
    mock_document_service.start_editing.assert_called_once_with(
        document_id="99", user_id="test_creator"
    )


# --- 편집 해제 (status) ---


def test_release_editing_status_success(override_document_endpoints, mock_document_service):
    """PATCH /document/{id}/status: body.status pending/approved 로 원본 상태 복구."""
    response = client.patch(
        "/api/v1/document/document/5/status",
        json={"status": "pending"},
        headers={"Authorization": "Bearer fake-token"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data.get("status") == "success"
    mock_document_service.release_editing.assert_called_once_with(
        document_id="5", user_id="test_creator", new_status="pending"
    )


def test_release_editing_status_approved(override_document_endpoints, mock_document_service):
    """status: approved 도 허용."""
    response = client.patch(
        "/api/v1/document/document/5/status",
        json={"status": "approved"},
        headers={"Authorization": "Bearer fake-token"},
    )

    assert response.status_code == 200
    mock_document_service.release_editing.assert_called_once_with(
        document_id="5", user_id="test_creator", new_status="approved"
    )


def test_release_editing_invalid_status_422(override_document_endpoints):
    """status 에 editing 등 잘못된 값이면 422."""
    response = client.patch(
        "/api/v1/document/document/5/status",
        json={"status": "editing"},
        headers={"Authorization": "Bearer fake-token"},
    )

    assert response.status_code == 422
