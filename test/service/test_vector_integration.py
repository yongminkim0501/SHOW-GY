import pytest
import os
import numpy as np
import asyncio
from unittest.mock import MagicMock, AsyncMock, patch
from service.document.client.embedding_provider import TextProcessor, EmbeddingProvider
from service.document.repo.vector_repo import VectorRepository
from service.document.pipeline.extraction import run_extraction_pipeline
from models import Document

# 1. DB 세션 모킹 Fixture
@pytest.fixture
def mock_db_session():
    """SQLAlchemy AsyncSession의 비동기 메서드들을 AsyncMock으로 설정"""
    mock = MagicMock()
    mock.execute = AsyncMock()
    mock.commit = AsyncMock()
    mock.rollback = AsyncMock()
    return mock

# 2. 청킹(Chunking) 기능 테스트
def test_text_processor_chunking():
    test_text = "ABCDE" * 100  # 500자
    processor = TextProcessor()
    
    # 기본 설정(500, 50) 대신 테스트용 파라미터 전달
    chunks = processor.split_text(test_text, chunk_size=100, overlap=20)
    
    assert len(chunks) > 1
    assert chunks[0][:10] == "ABCDEABCDE"
    assert len(chunks[0]) <= 100

# 3. 임베딩(Embedding) 생성 테스트
def test_embedding_provider_generation():
    provider = EmbeddingProvider()
    test_chunks = ["안녕하세요", "반갑습니다"]
    
    embeddings = provider.get_embeddings(test_chunks)
    
    assert isinstance(embeddings, np.ndarray)
    assert len(embeddings) == 2
    # 모델 차원 확인 (all-MiniLM-L6-v2 기준 384)
    assert embeddings.shape[1] == 384

# 4. 벡터 DB(FAISS) 저장 및 로드 테스트
@pytest.mark.asyncio
async def test_vector_repository_save_and_load(tmp_path):
    # BASE_DIR을 임시 디렉토리로 패치하여 테스트 격리
    with patch("service.document.vector_repo.VectorRepository.BASE_DIR", tmp_path):
        repo = VectorRepository(dimension=384)
        doc_id = 999
        test_embeddings = np.random.random((1, 384)).astype('float32')
        test_chunks = ["테스트 데이터"]

        await repo.add_documents(doc_id, test_embeddings, test_chunks)

        # 파일 생성 여부 확인
        assert os.path.exists(os.path.join(tmp_path, "faiss_index.index"))
        assert os.path.exists(os.path.join(tmp_path, "metadata.pkl"))
        
        # 다시 로드했을 때 데이터 일치 확인
        new_repo = VectorRepository(dimension=384)
        assert len(new_repo.metadata) == 1
        assert new_repo.metadata[0]["doc_id"] == 999

# 5. 전체 파이프라인(RDB + VDB) 통합 테스트
@pytest.mark.asyncio
async def test_run_extraction_pipeline_integration(mock_db_session):
    # Given
    doc_id = 1
    mock_doc = Document(id=doc_id, file_path="test.pdf", status="pending")
    
    # scalars().first() 호출 시 mock_doc 반환 설정
    mock_result = MagicMock()
    mock_result.scalars().first.return_value = mock_doc
    mock_db_session.execute.return_value = mock_result

    fake_extraction = {
        "text": "이것은 테스트 PDF의 내용입니다.",
        "has_text": True,
        "total_pages": 1,
        "structure": []
    }

    # 핵심 로직 Mocking: 실제 PDF 처리와 비동기 VDB 저장, AI 서버 프로파일 생성을 가로챔
    with patch("service.document.extraction._process_pdf_sync", return_value=fake_extraction), \
         patch("service.document.vector_repo.VectorRepository.add_documents", new_callable=AsyncMock) as mock_vector_add, \
         patch("service.document.extraction._build_and_save_profile", new_callable=AsyncMock):
        
        # When
        await run_extraction_pipeline(mock_db_session, doc_id)

        # Then
        # 1. RDB 상태 업데이트 확인
        assert mock_doc.status == "completed"
        # 2. Vector DB 저장 함수(Async) 호출 확인
        mock_vector_add.assert_called_once()
        # 3. 비동기 커밋 호출 확인
        mock_db_session.commit.assert_called_once()