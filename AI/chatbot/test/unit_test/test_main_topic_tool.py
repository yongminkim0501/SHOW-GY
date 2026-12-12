import pytest
from unittest.mock import AsyncMock, patch

from chatbot.langchain_service.tools.main_topic_tool import (
    get_data_in_jina_list, extract_final_response_sentence_candidate,
)

TOOL_PATH = "chatbot.langchain_service.tools.main_topic_tool"


# ──────────────────────────────────────────────
# NOTE: ranked_search 함수는 이번 변경에서 제거됨.
# 검색+랭킹 로직은 sub_topic_selection_node.parallel_search_node로 이동.
# 해당 로직은 test_nodes.py의 TestParallelSearchNode에서 테스트.
# ──────────────────────────────────────────────


# ──────────────────────────────────────────────
# 데이터 가공 함수 (get_data_in_jina_list는 이제 async)
# ──────────────────────────────────────────────

class TestGetDataInJinaList:
    @pytest.mark.asyncio
    async def test_content_truncated_to_700(self):
        """content가 700자로 잘림."""
        long_content = "가" * 1000
        result = await get_data_in_jina_list([{"title": "t", "content": long_content, "url": "u"}])
        assert len(result[0]["content"]) == 700

    @pytest.mark.asyncio
    async def test_missing_content(self):
        """content 없으면 빈 문자열."""
        result = await get_data_in_jina_list([{"title": "t", "url": "u"}])
        assert result[0]["content"] == ""

    @pytest.mark.asyncio
    async def test_empty_list(self):
        result = await get_data_in_jina_list([])
        assert result == []


class TestExtractFinalResponse:
    @pytest.mark.asyncio
    async def test_normal(self, sample_topic_response):
        """정상 주제문 리스트 → key_id + main_topic_sentence 리스트."""
        result = await extract_final_response_sentence_candidate(sample_topic_response)
        assert len(result) == 5
        assert all("key_id" in item and "main_topic_sentence" in item for item in result)

    @pytest.mark.asyncio
    async def test_not_list(self):
        """리스트가 아닌 입력 시 빈 리스트."""
        result = await extract_final_response_sentence_candidate("not a list")
        assert result == []

    @pytest.mark.asyncio
    async def test_missing_topic_key(self):
        """topic 키 없는 dict는 건너뜀."""
        result = await extract_final_response_sentence_candidate([{"not_topic": "value"}, {"topic": "유효"}])
        assert len(result) == 1
        assert result[0]["main_topic_sentence"] == "유효"

    @pytest.mark.asyncio
    async def test_empty_list(self):
        result = await extract_final_response_sentence_candidate([])
        assert result == []
