import pytest
import asyncio
from unittest.mock import patch, AsyncMock, MagicMock
from service.chatbot.chatbot_service import ChatBotService
from service.oauth.email_sender_service import MailSender
from test.concurrency.conftest import assert_concurrency

@pytest.mark.asyncio
async def test_chatbot_request_is_async():
    """챗봇 요청이 비동기(httpx)로 동작하는지 확인"""

    # ChatBotService 인스턴스 생성 (repo, document_service, redis_client는 mock)
    mock_repo = AsyncMock()
    mock_repo.check_session_exists = AsyncMock(return_value=False)
    mock_repo.generate_chat_session = AsyncMock()
    mock_document_service = MagicMock()
    mock_redis_client = AsyncMock()
    mock_redis_client.right_push = AsyncMock()
    service = ChatBotService(mock_repo, mock_document_service, mock_redis_client)

    # 1초 걸리는 비동기 응답 흉내 (AsyncMock)
    async def mock_post_delay(*args, **kwargs):
        await asyncio.sleep(1) # Non-blocking sleep
        return MagicMock(
            json=lambda: {"response_type": "exception", "data": {"final_response": "hello"}},
            status_code=200
        )

    # httpx.AsyncClient.post 메서드를 Mocking
    with patch("httpx.AsyncClient.post", side_effect=mock_post_delay):

        duration = await assert_concurrency(
            service.request_llm,
            [("query", "user1"), ("query", "user2"), ("query", "user3")]
        )

        # 3개를 보냈는데 1.1초 정도면 통과
        assert duration < 1.5
        print("✅ 챗봇 요청이 비동기로 병렬 처리되었습니다.")

@pytest.mark.asyncio
async def test_email_sending_is_async():
    """이메일 전송이 비동기(aiosmtplib)로 동작하는지 확인"""
    
    sender = MailSender()
    
    # 1초 걸리는 이메일 전송 흉내
    async def mock_send_delay(*args, **kwargs):
        await asyncio.sleep(1)
        return True
        
    with patch("aiosmtplib.send", side_effect=mock_send_delay):
        
        duration = await assert_concurrency(
            sender.send_email,
            [(None, "a@a.com"), (None, "b@b.com"), (None, "c@c.com")]
        )
        
        assert duration < 1.5
        print("✅ 이메일 전송이 비동기로 병렬 처리되었습니다.")