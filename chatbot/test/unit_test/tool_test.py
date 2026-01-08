import pytest
from unittest.mock import AsyncMock, patch
from chatbot.langchain_service.tools import save_data_in_redis
from chatbot.langchain_service.repos import save_redis_data, save_document_sentences
from core.security import create_unique_key

class TestMainWorkflowTool:
    @pytest.fixture
    def test_document(self):
        return "테스트 문서"
    @pytest.fixture
    def mock_redis(self):
        return AsyncMock()

    @pytest.mark.asyncio
    async def test_save_data_in_redis(self, test_document, mock_redis):
        # 기본 동작 테스트
        with patch("chatbot.langchain_service.tools.tool.save_redis_data", new_callable=AsyncMock) as mock_save_redis, \
            patch("chatbot.langchain_service.tools.tool.save_document_sentences", new_callable=AsyncMock) as mock_save_sentences, \
            patch("chatbot.langchain_service.tools.tool.create_unique_key", return_value = "test_key"):

            result = await save_data_in_redis(test_document, mock_redis)

            assert result == "test_key"
            mock_save_redis.assert_called_once()

    @pytest.mark.asyncio
    async def test_first_start_call(self, test_document, mock_redis):
        with patch("chatbot.langchain_sevice.")
