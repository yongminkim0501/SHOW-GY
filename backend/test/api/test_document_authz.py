"""
문서 엔드포인트 권한 검증 (IDOR 방어) 테스트.

커버리지 — 권한이 없는 사용자는 다음 엔드포인트에서 모두 404를 받아야 함:
  - GET    /document/{id}
  - GET    /document/{id}/profile
  - GET    /document/{id}/approved-list
  - POST   /document/{id}/evaluate  (document_id + ref_document_id 양쪽)
  - PATCH  /document/{id}/content
"""
from unittest.mock import MagicMock, AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from main import app
from api.v1.depends import get_db, get_current_user
from models import User
from service.document.repo.document_repo import DocumentRepository

client = TestClient(app)


@pytest.fixture
def mock_db():
    session = MagicMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.execute = AsyncMock()
    return session


@pytest.fixture
def mock_user():
    u = MagicMock(spec=User)
    u.user_id = "attacker_user"
    return u


@pytest.fixture(autouse=True)
def override_deps(mock_db, mock_user):
    async def _db():
        yield mock_db

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[get_current_user] = lambda: mock_user
    yield
    app.dependency_overrides = {}


@pytest.fixture
def deny_access():
    """접근 권한이 없는 사용자로 고정 (check_document_access / check_document_writer 모두 False)."""
    with patch.object(DocumentRepository, "check_document_access", new=AsyncMock(return_value=False)), \
         patch.object(DocumentRepository, "check_document_writer", new=AsyncMock(return_value=False)):
        yield


def test_get_document_detail_denied(deny_access):
    response = client.get("/api/v1/document/5")
    assert response.status_code == 404


def test_get_document_profile_denied(deny_access):
    response = client.get("/api/v1/document/5/profile")
    assert response.status_code == 404


def test_approved_list_denied(deny_access):
    response = client.get("/api/v1/document/5/approved-list")
    assert response.status_code == 404


def test_evaluate_denied_on_inp_document(deny_access):
    response = client.post("/api/v1/document/5/evaluate", json={})
    assert response.status_code == 404


def test_evaluate_denied_on_ref_document_even_if_inp_allowed(mock_db):
    """inp_document는 접근 가능하지만 ref_document는 다른 팀 소유인 경우."""
    inp_profile = {"version": "v1.0.0"}
    ref_profile = {"version": "v1.0.0"}

    # inp_profile 조회 결과만 준비
    inp_result = MagicMock()
    inp_result.scalars.return_value.first.return_value = inp_profile
    mock_db.execute = AsyncMock(return_value=inp_result)

    call_log = []

    async def access_mock(self, user_id, document_id):
        call_log.append(document_id)
        # 첫 호출 (inp=5) 허용, 두 번째 호출 (ref=999) 거절
        return document_id == 5

    with patch.object(DocumentRepository, "check_document_access", new=access_mock):
        response = client.post("/api/v1/document/5/evaluate", json={"ref_document_id": 999})

    assert response.status_code == 404
    # inp(5)와 ref(999) 모두 체크되었어야 함
    assert 5 in call_log
    assert 999 in call_log


def test_save_content_denied(deny_access):
    response = client.patch(
        "/api/v1/document/5/content",
        json={"delta_document": {"ops": [{"insert": "malicious\n"}]}}
    )
    assert response.status_code == 404


def test_save_content_writer_only(mock_db, mock_user):
    """팀 멤버이지만 creator가 아닌 경우에도 PATCH /content는 거절되어야 함."""
    with patch.object(DocumentRepository, "check_document_access", new=AsyncMock(return_value=True)), \
         patch.object(DocumentRepository, "check_document_writer", new=AsyncMock(return_value=False)):
        response = client.patch(
            "/api/v1/document/5/content",
            json={"delta_document": {"ops": [{"insert": "unauthorized edit\n"}]}}
        )
    assert response.status_code == 404
