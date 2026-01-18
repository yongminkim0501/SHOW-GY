import pytest
import asyncio
from unittest.mock import patch, AsyncMock, MagicMock
from service.chatbot.chatbot_service import request_llm
from service.oauth.email_sender_service import MailSender
from test.concurrency.conftest import assert_concurrency

@pytest.mark.asyncio
async def test_chatbot_request_is_async():
    """챗봇 요청이 비동기(httpx)로 동작하는지 확인"""
    
    # 1초 걸리는 비동기 응답 흉내 (AsyncMock)
    async def mock_post_delay(*args, **kwargs):
        await asyncio.sleep(1) # Non-blocking sleep
        return MagicMock(json=lambda: {"response": "hello"})

    # httpx.AsyncClient.post 메서드를 Mocking
    with patch("httpx.AsyncClient.post", side_effect=mock_post_delay):
        
        duration = await assert_concurrency(
            request_llm,
            [("query1", "doc"), ("query2", "doc"), ("query3", "doc")]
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