"""
extraction 파이프라인의 DocumentProfile 생성 연결 테스트
- 추출 완료 후 AI 서버 build-profile 호출 → DB 저장
- AI 서버 실패 시 extraction은 정상 완료 (profile만 실패)
- 텍스트 없는 문서는 profile 생성 건너뜀
"""
import pytest
from unittest.mock import MagicMock, AsyncMock, patch
from service.document.pipeline.extraction import run_extraction_pipeline, _build_and_save_profile
from models import Document, DocumentProfile


@pytest.fixture
def mock_db():
    mock = MagicMock()
    mock.execute = AsyncMock()
    mock.commit = AsyncMock()
    mock.rollback = AsyncMock()
    mock.add = MagicMock()
    return mock


# --- _build_and_save_profile unit tests ---

@patch("service.document.extraction.httpx.AsyncClient")
async def test_build_and_save_profile_success(MockClient, mock_db):
    """AI 서버가 정상 응답 → DocumentProfile 저장"""
    profile_data = {"version": "v1.0.0", "structure": {"line_count": 10}}

    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.raise_for_status = MagicMock()
    mock_response.json.return_value = {"status": "success", "data": profile_data}

    mock_client_instance = AsyncMock()
    mock_client_instance.post = AsyncMock(return_value=mock_response)
    mock_client_instance.__aenter__ = AsyncMock(return_value=mock_client_instance)
    mock_client_instance.__aexit__ = AsyncMock(return_value=False)
    MockClient.return_value = mock_client_instance

    # DB에 기존 profile 없음
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = None
    mock_db.execute = AsyncMock(return_value=mock_result)

    await _build_and_save_profile(mock_db, doc_id=5, text="테스트 문서")

    # DB에 새 profile 추가
    mock_db.add.assert_called_once()
    added_obj = mock_db.add.call_args[0][0]
    assert isinstance(added_obj, DocumentProfile)
    assert added_obj.document_id == 5
    assert added_obj.profile_data == profile_data
    mock_db.commit.assert_called()


@patch("service.document.extraction.flag_modified")
@patch("service.document.extraction.httpx.AsyncClient")
async def test_build_and_save_profile_upsert(MockClient, mock_flag, mock_db):
    """기존 profile이 있으면 업데이트"""
    new_data = {"version": "v1.0.0", "structure": {"line_count": 20}}

    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json.return_value = {"status": "success", "data": new_data}

    mock_client_instance = AsyncMock()
    mock_client_instance.post = AsyncMock(return_value=mock_response)
    mock_client_instance.__aenter__ = AsyncMock(return_value=mock_client_instance)
    mock_client_instance.__aexit__ = AsyncMock(return_value=False)
    MockClient.return_value = mock_client_instance

    # 기존 profile 존재
    existing = MagicMock(spec=DocumentProfile)
    existing.document_id = 5
    existing.profile_data = {"version": "v1.0.0", "structure": {"line_count": 10}}

    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = existing
    mock_db.execute = AsyncMock(return_value=mock_result)

    await _build_and_save_profile(mock_db, doc_id=5, text="업데이트 문서")

    # 기존 객체 업데이트 (add 호출 안 함)
    assert existing.profile_data == new_data
    mock_db.add.assert_not_called()
    mock_db.commit.assert_called()
    mock_flag.assert_called_once()


@patch("service.document.extraction.httpx.AsyncClient")
async def test_build_and_save_profile_ai_empty_response(MockClient, mock_db):
    """AI 서버가 빈 data 반환 → ValueError"""
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json.return_value = {"status": "success", "data": None}

    mock_client_instance = AsyncMock()
    mock_client_instance.post = AsyncMock(return_value=mock_response)
    mock_client_instance.__aenter__ = AsyncMock(return_value=mock_client_instance)
    mock_client_instance.__aexit__ = AsyncMock(return_value=False)
    MockClient.return_value = mock_client_instance

    with pytest.raises(ValueError, match="빈 프로파일"):
        await _build_and_save_profile(mock_db, doc_id=5, text="테스트")


# --- extraction pipeline에서 profile 연결 테스트 ---

@patch("service.document.extraction._build_and_save_profile", new_callable=AsyncMock)
@patch("service.document.extraction._process_pdf_sync")
@patch("service.document.vector_repo.VectorRepository.add_documents", new_callable=AsyncMock)
async def test_extraction_calls_build_profile(mock_vdb, mock_pdf, mock_profile, mock_db):
    """추출 성공 시 _build_and_save_profile이 호출됨"""
    doc = Document(id=1, file_path="/tmp/test.pdf")
    mock_result = MagicMock()
    mock_result.scalars().first.return_value = doc
    mock_db.execute.return_value = mock_result

    mock_pdf.return_value = {
        "text": "문서 내용",
        "has_text": True,
        "total_pages": 1,
        "structure": [],
    }

    await run_extraction_pipeline(mock_db, 1)

    mock_profile.assert_called_once_with(mock_db, 1, "문서 내용")


@patch("service.document.extraction._build_and_save_profile", new_callable=AsyncMock)
@patch("service.document.extraction._process_pdf_sync")
@patch("service.document.vector_repo.VectorRepository.add_documents", new_callable=AsyncMock)
async def test_extraction_no_profile_for_no_text(mock_vdb, mock_pdf, mock_profile, mock_db):
    """텍스트 없는 문서는 profile 생성 건너뜀"""
    doc = Document(id=2, file_path="/tmp/empty.pdf")
    mock_result = MagicMock()
    mock_result.scalars().first.return_value = doc
    mock_db.execute.return_value = mock_result

    mock_pdf.return_value = {
        "text": "",
        "has_text": False,
        "total_pages": 1,
        "structure": [],
    }

    await run_extraction_pipeline(mock_db, 2)

    mock_profile.assert_not_called()


@patch("service.document.extraction._build_and_save_profile", new_callable=AsyncMock)
@patch("service.document.extraction._process_pdf_sync")
@patch("service.document.vector_repo.VectorRepository.add_documents", new_callable=AsyncMock)
async def test_extraction_continues_when_profile_fails(mock_vdb, mock_pdf, mock_profile, mock_db):
    """profile 생성 실패해도 extraction은 정상 완료"""
    doc = Document(id=3, file_path="/tmp/test.pdf")
    mock_result = MagicMock()
    mock_result.scalars().first.return_value = doc
    mock_db.execute.return_value = mock_result

    mock_pdf.return_value = {
        "text": "문서 내용",
        "has_text": True,
        "total_pages": 1,
        "structure": [],
    }

    mock_profile.side_effect = Exception("AI 서버 연결 실패")

    # extraction은 정상 완료 (에러 안 남)
    await run_extraction_pipeline(mock_db, 3)

    assert doc.status == "completed"
    mock_db.commit.assert_called()
