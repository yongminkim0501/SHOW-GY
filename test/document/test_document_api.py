"""
문서 API 엔드포인트 검증: 업로드, 휴지통, start-editing, status.
"""
from pathlib import Path
from unittest.mock import MagicMock, AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from main import app
from api.v1.depends import get_db, get_document_service, get_current_user, get_team_service
from models import User
from schemas.document_schema import DocumentTrashResponse, DocumentStatus


client = TestClient(app)


# --- Fixtures ---


@pytest.fixture
def mock_db_session():
    """AsyncSession 형태의 mock. commit/refresh 후 new_doc.id 설정."""
    session = MagicMock()
    pending_objects = []

    def _add(obj):
        pending_objects.append(obj)

    async def _flush():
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
    svc.restore_from_trash = AsyncMock(
        return_value=DocumentTrashResponse(status="success", document_id="1")
    )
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
@patch("api.v1.endpoints.business_router.document.document_router.get_user_draft_upload_path")
def test_upload_document_success(mock_get_draft, mock_pipeline, mock_db_session, mock_user, tmp_path, override_get_db):
    """POST /document/upload: 파일이 drafts 경로에 저장되고 Document/Relation이 DB에 추가된다."""
    save_path = tmp_path / "teams" / "team1" / "members" / "test_creator" / "drafts" / "abc123_report.pdf"
    save_path.parent.mkdir(parents=True, exist_ok=True)
    mock_get_draft.return_value = (save_path, str(save_path))

    # get_current_user 오버라이드
    app.dependency_overrides[get_current_user] = lambda: mock_user

    # team_service mock
    mock_team_service = MagicMock()
    mock_team = MagicMock()
    mock_team.team_id = "team1"
    mock_team_service.get_team_code_by_team_name = AsyncMock(return_value=mock_team)
    mock_team_service.get_leader_id_by_team_code = AsyncMock(return_value="approver1")
    app.dependency_overrides[get_team_service] = lambda: mock_team_service

    files = {"file": ("report.pdf", b"pdf content here", "application/pdf")}

    response = client.post("/api/v1/document/upload", params={"team_name": "test_team"}, files=files)

    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "report.pdf"
    assert data["status"] == DocumentStatus.PENDING
    assert data["file_path"] == str(save_path)

    assert save_path.exists()
    assert save_path.read_bytes() == b"pdf content here"

    assert mock_db_session.add.call_count >= 2  # Document + DocumentRelation
    mock_pipeline.assert_called_once()

    # cleanup
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_team_service, None)


@patch("api.v1.endpoints.business_router.document.document_router.run_extraction_pipeline", new_callable=AsyncMock)
@patch("api.v1.endpoints.business_router.document.document_router.get_user_draft_upload_path")
def test_upload_document_validation_error(mock_get_draft, mock_pipeline, mock_user, override_get_db):
    """업로드 시 필수 파라미터(file) 없으면 422."""
    mock_get_draft.return_value = (Path("/tmp/x.pdf"), "/tmp/x.pdf")
    app.dependency_overrides[get_current_user] = lambda: mock_user

    # team_service mock
    mock_team_service = MagicMock()
    mock_team = MagicMock()
    mock_team.team_id = "team1"
    mock_team_service.get_team_code_by_team_name = AsyncMock(return_value=mock_team)
    app.dependency_overrides[get_team_service] = lambda: mock_team_service

    response = client.post(
        "/api/v1/document/upload",
        params={"team_name": "test_team"},  # file 누락
    )

    assert response.status_code == 422

    # cleanup
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_team_service, None)


# --- 휴지통 이동 ---


def test_move_to_trash_success(override_document_endpoints, mock_document_service):
    """PATCH /document/{id}/trash: 200 + document_id 반환."""
    response = client.patch(
        "/api/v1/document/1/trash",
        headers={"Authorization": "Bearer fake-token"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data.get("document_id") == "1"
    mock_document_service.move_to_trash.assert_called_once_with(
        document_id="1", user_id="test_creator"
    )


def test_restore_from_trash_success(override_document_endpoints, mock_document_service):
    """PATCH /document/{id}/restore: 200 + document_id 반환."""
    response = client.patch(
        "/api/v1/document/1/restore",
        headers={"Authorization": "Bearer fake-token"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data.get("document_id") == "1"
    mock_document_service.restore_from_trash.assert_called_once_with(
        document_id="1", user_id="test_creator"
    )


def test_move_to_trash_unauthorized_without_token(mock_document_service, mock_user):
    """휴지통 이동은 인증 필요. 토큰 없으면 401."""
    app.dependency_overrides[get_document_service] = lambda: mock_document_service
    app.dependency_overrides[get_current_user] = lambda: mock_user
    try:
        # get_current_user가 Bearer 토큰을 요구하므로, 오버라이드 없이 호출하면 401
        app.dependency_overrides.pop(get_current_user, None)
        response = client.patch("/api/v1/document/1/trash")
        assert response.status_code == 401
    finally:
        app.dependency_overrides.pop(get_document_service, None)
        app.dependency_overrides.pop(get_current_user, None)


# --- 편집 시작 (start-editing) ---


def test_start_editing_success(override_document_endpoints, mock_document_service):
    """PATCH /document/{id}/start-editing: 200 + 복사본 생성."""
    mock_document_service.start_editing.return_value = {
        "copy_document_id": 100,
        "source_document_id": 99,
        "file_path": "/document/teams/t1/members/test_creator/drafts/copy.pdf",
    }
    response = client.patch(
        "/api/v1/document/99/start-editing",
        headers={"Authorization": "Bearer fake-token"},
    )

    assert response.status_code == 200
    data = response.json()
    assert data.get("status") == "success"
    assert "복사본" in data.get("message", "")
    assert data["data"]["copy_document_id"] == 100
    mock_document_service.start_editing.assert_called_once_with(
        document_id="99", user_id="test_creator"
    )


# --- 편집 해제 (status) ---


def test_release_editing_status_success(override_document_endpoints, mock_document_service):
    """PATCH /document/{id}/status: body.status pending/approved 로 원본 상태 복구."""
    response = client.patch(
        "/api/v1/document/5/status",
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
        "/api/v1/document/5/status",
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
        "/api/v1/document/5/status",
        json={"status": "editing"},
        headers={"Authorization": "Bearer fake-token"},
    )

    assert response.status_code == 422
