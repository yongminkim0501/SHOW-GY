import pytest
from unittest.mock import AsyncMock, patch

from chatbot.states.state import MainTopicState
from chatbot.nodes.sub_topic_selection_node import (
    generate_query_node, parallel_search_node, topic_generation_node,
)

NODE_PATH = "chatbot.nodes.sub_topic_selection_node"


# ──────────────────────────────────────────────
# generate_query_node
# ──────────────────────────────────────────────

class TestGenerateQueryNode:
    @pytest.mark.asyncio
    async def test_normal(self, mock_config, sample_document_sentences):
        """정상 흐름: 문서 로드 → LLM 검색어 생성."""
        state = MainTopicState(
            redis_original_id="doc:test123",
            query="AI 기술 동향",
            search_query="",
        )

        with patch(f"{NODE_PATH}.get_document_as_sentence_list", new_callable=AsyncMock, return_value=sample_document_sentences), \
             patch(f"{NODE_PATH}.generate_search_query", new_callable=AsyncMock, return_value="인공지능 동향 2026"):

            result = await generate_query_node(state, mock_config)

        assert result["search_query"] == "인공지능 동향 2026"

    @pytest.mark.asyncio
    async def test_redis_fail_fallback(self, mock_config):
        """Redis 실패 시에도 검색어 생성 진행."""
        state = MainTopicState(
            redis_original_id="doc:broken",
            query="테스트",
        )

        with patch(f"{NODE_PATH}.get_document_as_sentence_list", new_callable=AsyncMock, side_effect=Exception("Redis down")), \
             patch(f"{NODE_PATH}.generate_search_query", new_callable=AsyncMock, return_value="테스트 검색어"):

            result = await generate_query_node(state, mock_config)

        assert result["search_query"] == "테스트 검색어"

    @pytest.mark.asyncio
    async def test_llm_fail_fallback(self, mock_config, sample_document_sentences):
        """LLM 실패 시 원본 쿼리로 fallback."""
        state = MainTopicState(
            redis_original_id="doc:test",
            query="원본 쿼리",
        )

        with patch(f"{NODE_PATH}.get_document_as_sentence_list", new_callable=AsyncMock, return_value=sample_document_sentences), \
             patch(f"{NODE_PATH}.generate_search_query", new_callable=AsyncMock, side_effect=Exception("LLM error")):

            result = await generate_query_node(state, mock_config)

        assert result["search_query"] == "원본 쿼리"

    @pytest.mark.asyncio
    async def test_all_fail_fallback(self, mock_config):
        """Redis + LLM 전부 실패 시 '문서 요약' fallback."""
        state = MainTopicState(redis_original_id="doc:test")

        with patch(f"{NODE_PATH}.get_document_as_sentence_list", new_callable=AsyncMock, side_effect=Exception("fail")), \
             patch(f"{NODE_PATH}.generate_search_query", new_callable=AsyncMock, side_effect=Exception("fail")):

            result = await generate_query_node(state, mock_config)

        assert result["search_query"] == "문서 요약"


# ──────────────────────────────────────────────
# parallel_search_node
# 변경사항: ranked_search 제거, 직접 google/naver 검색 + rerank_search_results +
#           jina 크롤링 [:3] + get_data_in_jina_list 파이프라인으로 변경
# ──────────────────────────────────────────────

class TestParallelSearchNode:
    @pytest.mark.asyncio
    async def test_normal(self):
        """정상 흐름: 검색 → rerank → jina 크롤링 → 가공 → main_topic 반환."""
        state = MainTopicState(search_query="AI 기술")

        google_results = [
            {"title": f"제목{i}", "link": f"https://g.com/{i}", "snippet": f"설명{i}"}
            for i in range(3)
        ]
        naver_links = ["https://n.com/1", "https://n.com/2"]
        jina_data = [{"title": "t", "content": "내용1", "url": "https://g.com/0"}]
        processed_data = [{"title": "t", "content": "내용1", "url": "https://g.com/0"}]

        with patch(f"{NODE_PATH}.get_google_list", new_callable=AsyncMock, return_value=google_results), \
             patch(f"{NODE_PATH}.get_naver_list", new_callable=AsyncMock, return_value=naver_links), \
             patch(f"{NODE_PATH}.rerank_search_results", new_callable=AsyncMock, return_value=google_results[:3]), \
             patch(f"{NODE_PATH}.get_url_content_by_jina", new_callable=AsyncMock, return_value=jina_data), \
             patch(f"{NODE_PATH}.get_data_in_jina_list", new_callable=AsyncMock, return_value=processed_data):

            result = await parallel_search_node(state)

        assert "main_topic" in result
        assert isinstance(result["main_topic"], list)

    @pytest.mark.asyncio
    async def test_search_fail(self):
        """양쪽 검색엔진 모두 실패 시 빈 리스트."""
        state = MainTopicState(search_query="테스트")

        with patch(f"{NODE_PATH}.get_google_list", new_callable=AsyncMock, side_effect=Exception("fail")), \
             patch(f"{NODE_PATH}.get_naver_list", new_callable=AsyncMock, side_effect=Exception("fail")):

            result = await parallel_search_node(state)

        assert result["main_topic"] == []

    @pytest.mark.asyncio
    async def test_empty_query(self):
        """빈 쿼리도 처리."""
        state = MainTopicState(search_query="")

        with patch(f"{NODE_PATH}.get_google_list", new_callable=AsyncMock, return_value=[]), \
             patch(f"{NODE_PATH}.get_naver_list", new_callable=AsyncMock, return_value=[]), \
             patch(f"{NODE_PATH}.rerank_search_results", new_callable=AsyncMock, return_value=[]), \
             patch(f"{NODE_PATH}.get_url_content_by_jina", new_callable=AsyncMock, return_value=[]), \
             patch(f"{NODE_PATH}.get_data_in_jina_list", new_callable=AsyncMock, return_value=[]):

            result = await parallel_search_node(state)

        assert result["main_topic"] == []


# ──────────────────────────────────────────────
# topic_generation_node
# ──────────────────────────────────────────────

class TestTopicGenerationNode:
    @pytest.mark.asyncio
    async def test_normal(self, mock_config, sample_document_sentences, sample_topic_response):
        """정상 흐름: 검색 결과 + 문서 → 주제문 5개 생성."""
        state = MainTopicState(
            redis_original_id="doc:test",
            main_topic=["검색 내용 1", "검색 내용 2"],
        )
        final_candidates = [
            {"key_id": f"abc{i}", "main_topic_sentence": f"주제{i}"}
            for i in range(5)
        ]

        with patch(f"{NODE_PATH}.get_document_as_sentence_list", new_callable=AsyncMock, return_value=sample_document_sentences), \
             patch(f"{NODE_PATH}.generate_main_topic_sentence", new_callable=AsyncMock, return_value=sample_topic_response), \
             patch(f"{NODE_PATH}.extract_final_response_sentence_candidate", new_callable=AsyncMock, return_value=final_candidates):

            result = await topic_generation_node(state, mock_config)

        assert len(result["final_response"]) == 5
        assert all("key_id" in item for item in result["final_response"])

    @pytest.mark.asyncio
    async def test_empty_search_results(self, mock_config, sample_document_sentences):
        """검색 결과 없어도 문서만으로 주제문 생성 시도."""
        state = MainTopicState(
            redis_original_id="doc:test",
            main_topic=[],
        )

        with patch(f"{NODE_PATH}.get_document_as_sentence_list", new_callable=AsyncMock, return_value=sample_document_sentences), \
             patch(f"{NODE_PATH}.generate_main_topic_sentence", new_callable=AsyncMock, return_value=[{"topic": "문서 기반 주제"}]), \
             patch(f"{NODE_PATH}.extract_final_response_sentence_candidate", new_callable=AsyncMock, return_value=[
                 {"key_id": "abc1", "main_topic_sentence": "문서 기반 주제"},
             ]):

            result = await topic_generation_node(state, mock_config)

        assert len(result["final_response"]) == 1
