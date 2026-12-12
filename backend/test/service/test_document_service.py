import pytest
from unittest.mock import MagicMock, AsyncMock, patch
from service.document.pipeline.extraction import run_extraction_pipeline
from models import Document
from core.exceptions import InternalServerError

@pytest.fixture
def mock_db_session():
    """SQLAlchemy AsyncSession의 비동기 메서드들을 AsyncMock으로 설정"""
    mock = MagicMock()
    mock.execute = AsyncMock()
    mock.commit = AsyncMock()
    mock.rollback = AsyncMock()
    return mock

@patch("service.document.extraction._process_pdf_sync")
@patch("service.document.vector_repo.VectorRepository.add_documents", new_callable=AsyncMock)
async def test_extraction_success(mock_vector_add, mock_process_pdf, mock_db_session):
    # Given
    doc_id = 1
    mock_doc = Document(id=doc_id, file_path="/tmp/test.pdf")

    # scalars().first() 호출 시 mock_doc 반환 설정
    mock_result = MagicMock()
    mock_result.scalars().first.return_value = mock_doc
    mock_db_session.execute.return_value = mock_result

    # PDF 처리 결과 설정
    mock_process_pdf.return_value = {
        "text": "Hello World",
        "has_text": True,
        "total_pages": 1,
        "structure": [{'fontname': 'Arial', 'size': 12}]
    }

    # When
    await run_extraction_pipeline(mock_db_session, doc_id)

    # Then
    # 결과 데이터가 잘 들어갔는지 확인
    assert mock_doc.status == "completed"
    assert "Hello World" in mock_doc.extracted_data["text"]
    assert mock_doc.extracted_data["total_pages"] == 1
    mock_db_session.commit.assert_called()  # 커밋 호출 확인

@patch("service.document.extraction._process_pdf_sync")
async def test_extraction_failed_exception(mock_process_pdf, mock_db_session):
    # Given
    mock_doc = Document(id=1, file_path="bad.pdf")

    mock_result = MagicMock()
    mock_result.scalars().first.return_value = mock_doc
    mock_db_session.execute.return_value = mock_result

    # PDF 처리 시 에러 발생 가정
    mock_process_pdf.side_effect = Exception("File Corrupted")

    # When & Then
    with pytest.raises(InternalServerError):
        await run_extraction_pipeline(mock_db_session, 1)

    # 실패 시 rollback + update 쿼리 호출 확인
    mock_db_session.rollback.assert_called()
    # select 1회 + update(status=failed) 1회 → execute 최소 2회
    assert mock_db_session.execute.await_count >= 2
