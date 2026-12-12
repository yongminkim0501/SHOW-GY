import pytest
import time
import asyncio
from unittest.mock import patch, MagicMock
from service.document.pipeline.extraction import run_extraction_pipeline
from service.user.user_service import UserService
from test.concurrency.conftest import assert_concurrency

# 1초 동안 멈추는(Blocking) 가짜 함수
def mock_heavy_sync_task(*args, **kwargs):
    time.sleep(1) 
    return {"text": "done", "has_text": True}

@pytest.mark.asyncio
async def test_pdf_extraction_is_non_blocking():
    """문서 추출(PDF)이 비동기(Thread)로 동작하여 서버를 막지 않는지 확인"""
    
    # DB 세션 Mocking
    mock_db = MagicMock()
    mock_db.execute = MagicMock()
    mock_db.commit = MagicMock()
    
    # Future 객체로 세팅 (AsyncMock)
    f = asyncio.Future()
    f.set_result(MagicMock()) # result.scalars().first() 등 대응
    mock_db.execute.return_value = f

    # [핵심] _process_pdf_sync 함수를 '1초 멈추는 함수'로 바꿔치기
    with patch("service.document.extraction._process_pdf_sync", side_effect=mock_heavy_sync_task):
        
        # 3개를 동시에 시킴 (동기였다면 3초 걸림)
        duration = await assert_concurrency(
            run_extraction_pipeline, 
            [(mock_db, 1), (mock_db, 2), (mock_db, 3)]
        )
        
        # 비동기라면 1.5초 안에는 끝나야 함 (오버헤드 고려)
        assert duration < 1.5
        print("✅ PDF 추출이 비동기 스레드에서 병렬로 실행되었습니다.")

@pytest.mark.asyncio
async def test_password_hashing_is_non_blocking():
    """비밀번호 해싱이 비동기(Thread)로 동작하는지 확인"""
    
    # 1초 멈추는 가짜 해싱 함수
    def mock_hash_sync(pw):
        time.sleep(1)
        return "hashed"
        
    # UserService의 내부 hash_password를 가짜로 대체
    # 주의: 실제로 core.security.hash_password를 패치해야 함
    with patch("core.security.hash_password_sync", side_effect=mock_hash_sync):
        
        # 실제로는 await hash_password(...)를 호출하는 래퍼를 테스트
        from core.security import hash_password
        
        duration = await assert_concurrency(
            hash_password,
            [("pw1",), ("pw2",), ("pw3",)]
        )
        
        assert duration < 1.5
        print("✅ 비밀번호 해싱이 비동기 스레드에서 병렬로 실행되었습니다.")