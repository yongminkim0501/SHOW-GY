"""E2E 워크플로우 테스트 — 서브그래프 전체를 compile → ainvoke.
외부 의존성(Redis, LLM, 검색 API)은 전부 mock."""
import pytest
from unittest.mock import AsyncMock, patch

from chatbot.states.state import MainTopicState
from chatbot.workflows.sub_main_topic_selection_workflow import topic_sub_graph

NODE_PATH = "chatbot.nodes.sub_topic_selection_node"


class TestTopicSelectionE2E:
    @pytest.mark.asyncio
    async def test_full_workflow(self, sample_document_sentences, sample_topic_response):
        """전체 파이프라인: 쿼리 생성 → 검색+랭킹 → 주제문 생성."""
        final_candidates = [
            {"key_id": f"id{i}", "main_topic_sentence": sample_topic_response[i]["topic"]}
            for i in range(5)
        ]

        google_results = [
            {"title": f"제목{i}", "link": f"https://g.com/{i}", "snippet": f"설명{i}"}
            for i in range(3)
        ]
        naver_links = ["https://n.com/1", "https://n.com/2"]
        jina_data = [{"title": "t", "content": "검색 본문", "url": "https://g.com/0"}]
        processed_data = [{"title": "t", "content": "검색 본문", "url": "https://g.com/0"}]

        with patch(f"{NODE_PATH}.get_document_as_sentence_list", new_callable=AsyncMock, return_value=sample_document_sentences), \
             patch(f"{NODE_PATH}.generate_search_query", new_callable=AsyncMock, return_value="AI 기술 동향"), \
             patch(f"{NODE_PATH}.get_google_list", new_callable=AsyncMock, return_value=google_results), \
             patch(f"{NODE_PATH}.get_naver_list", new_callable=AsyncMock, return_value=naver_links), \
             patch(f"{NODE_PATH}.rerank_search_results", new_callable=AsyncMock, return_value=google_results), \
             patch(f"{NODE_PATH}.get_url_content_by_jina", new_callable=AsyncMock, return_value=jina_data), \
             patch(f"{NODE_PATH}.get_data_in_jina_list", new_callable=AsyncMock, return_value=processed_data), \
             patch(f"{NODE_PATH}.generate_main_topic_sentence", new_callable=AsyncMock, return_value=sample_topic_response), \
             patch(f"{NODE_PATH}.extract_final_response_sentence_candidate", new_callable=AsyncMock, return_value=final_candidates):

            graph = topic_sub_graph.compile()
            initial_state = MainTopicState(
                redis_original_id="doc:test-e2e",
                query="인공지능 기술 동향에 대해 알려줘",
            )
            config = {"configurable": {"redis_client": AsyncMock()}}
            result = await graph.ainvoke(initial_state, config=config)

        assert len(result["final_response"]) == 5
        assert all("key_id" in item for item in result["final_response"])
        assert all("main_topic_sentence" in item for item in result["final_response"])
        assert result["search_query"] == "AI 기술 동향"

    @pytest.mark.asyncio
    async def test_workflow_all_search_fail(self, sample_document_sentences):
        """검색 전부 실패해도 문서만으로 주제문 생성 완료."""
        final_candidates = [
            {"key_id": "id1", "main_topic_sentence": "문서 기반 주제문"}
        ]

        with patch(f"{NODE_PATH}.get_document_as_sentence_list", new_callable=AsyncMock, return_value=sample_document_sentences), \
             patch(f"{NODE_PATH}.generate_search_query", new_callable=AsyncMock, return_value="테스트"), \
             patch(f"{NODE_PATH}.get_google_list", new_callable=AsyncMock, side_effect=Exception("Google fail")), \
             patch(f"{NODE_PATH}.get_naver_list", new_callable=AsyncMock, side_effect=Exception("Naver fail")), \
             patch(f"{NODE_PATH}.generate_main_topic_sentence", new_callable=AsyncMock, return_value=[{"topic": "문서 기반 주제문"}]), \
             patch(f"{NODE_PATH}.extract_final_response_sentence_candidate", new_callable=AsyncMock, return_value=final_candidates):

            graph = topic_sub_graph.compile()
            initial_state = MainTopicState(
                redis_original_id="doc:test-e2e-fail",
                query="테스트",
            )
            config = {"configurable": {"redis_client": AsyncMock()}}
            result = await graph.ainvoke(initial_state, config=config)

        assert len(result["final_response"]) == 1
        assert result["main_topic"] == []

    @pytest.mark.asyncio
    async def test_workflow_query_generation_fallback(self, sample_document_sentences, sample_topic_response):
        """쿼리 생성 실패 시 원본 query로 fallback 후 나머지 정상 진행."""
        final_candidates = [
            {"key_id": f"id{i}", "main_topic_sentence": sample_topic_response[i]["topic"]}
            for i in range(5)
        ]

        google_results = [
            {"title": f"제목{i}", "link": f"https://g.com/{i}", "snippet": f"설명{i}"}
            for i in range(3)
        ]
        jina_data = [{"title": "t", "content": "본문1", "url": "https://g.com/0"}]
        processed_data = [{"title": "t", "content": "본문1", "url": "https://g.com/0"}]

        with patch(f"{NODE_PATH}.get_document_as_sentence_list", new_callable=AsyncMock, return_value=sample_document_sentences), \
             patch(f"{NODE_PATH}.generate_search_query", new_callable=AsyncMock, side_effect=Exception("LLM down")), \
             patch(f"{NODE_PATH}.get_google_list", new_callable=AsyncMock, return_value=google_results), \
             patch(f"{NODE_PATH}.get_naver_list", new_callable=AsyncMock, return_value=[]), \
             patch(f"{NODE_PATH}.rerank_search_results", new_callable=AsyncMock, return_value=google_results), \
             patch(f"{NODE_PATH}.get_url_content_by_jina", new_callable=AsyncMock, return_value=jina_data), \
             patch(f"{NODE_PATH}.get_data_in_jina_list", new_callable=AsyncMock, return_value=processed_data), \
             patch(f"{NODE_PATH}.generate_main_topic_sentence", new_callable=AsyncMock, return_value=sample_topic_response), \
             patch(f"{NODE_PATH}.extract_final_response_sentence_candidate", new_callable=AsyncMock, return_value=final_candidates):

            graph = topic_sub_graph.compile()
            initial_state = MainTopicState(
                redis_original_id="doc:test-e2e-fallback",
                query="원본 쿼리 그대로",
            )
            config = {"configurable": {"redis_client": AsyncMock()}}
            result = await graph.ainvoke(initial_state, config=config)

        assert result["search_query"] == "원본 쿼리 그대로"
        assert len(result["final_response"]) == 5
