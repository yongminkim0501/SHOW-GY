import pytest
from unittest.mock import MagicMock, patch
from service.document.extraction import run_extraction_pipeline
from models import Document
from core.exceptions import InternalServerError

@pytest.fixture
def mock_db_session():
    return MagicMock()

@patch("service.document.extraction.pdfplumber.open")
def test_extraction_success(mock_pdf_open, mock_db_session):
    # Given
    doc_id = 1
    # 1. DB에서 문서 찾기 Mock
    mock_doc = Document(id=doc_id, file_path="/tmp/test.pdf")
    mock_db_session.query.return_value.filter.return_value.first.return_value = mock_doc

    # 2. PDF 파일 및 페이지 Mock
    mock_pdf = MagicMock()
    mock_page = MagicMock()
    
    # 페이지 설정 (텍스트, 폰트 정보 등)
    mock_page.extract_text.return_value = "Hello World"
    mock_page.chars = [{'fontname': 'Arial', 'size': 12, 'x0': 10, 'top': 10, 'x1': 20, 'bottom': 20}]
    mock_page.page_number = 1
    mock_page.width = 100
    mock_page.height = 100
    
    mock_pdf.pages = [mock_page]
    
    # Context Manager (__enter__) 처리를 위해 return_value 설정
    mock_pdf_open.return_value.__enter__.return_value = mock_pdf

    # When
    run_extraction_pipeline(mock_db_session, doc_id)

    # Then
    # 결과 데이터가 잘 들어갔는지 확인
    assert mock_doc.status == "completed"
    assert "Hello World" in mock_doc.extracted_data["text"]
    assert mock_doc.extracted_data["total_pages"] == 1
    mock_db_session.commit.assert_called() # 커밋 호출 확인

@patch("service.document.extraction.pdfplumber.open")
def test_extraction_failed_exception(mock_pdf_open, mock_db_session):
    # Given
    mock_doc = Document(id=1, file_path="bad.pdf")
    mock_db_session.query.return_value.filter.return_value.first.return_value = mock_doc

    # PDF 열다가 에러 발생 가정
    mock_pdf_open.side_effect = Exception("File Corrupted")

    # When & Then
    with pytest.raises(InternalServerError):
        run_extraction_pipeline(mock_db_session, 1)
    
    # 실패 시 상태 업데이트 확인
    assert mock_doc.status == "failed"
    mock_db_session.rollback.assert_called() # 롤백 호출 확인