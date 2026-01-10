import pytest
from fastapi import Request
from core.handlers import global_exception_handler
from core.exceptions import BaseCustomException
from unittest.mock import MagicMock

# 테스트용 커스텀 예외 정의
class TestException(BaseCustomException):
    def __init__(self):
        super().__init__(status_code=400, message="Test Error Message")

@pytest.mark.asyncio
async def test_global_exception_handler():
    # Given
    mock_request = MagicMock(spec=Request)
    mock_request.url.path = "/test/path"
    
    exc = TestException()

    # When
    response = await global_exception_handler(mock_request, exc)

    # Then
    assert response.status_code == 400
    
    # JSONResponse 본문 확인
    body = response.body.decode()
    assert "TestException" in body
    assert "Test Error Message" in body
    assert "/test/path" in body