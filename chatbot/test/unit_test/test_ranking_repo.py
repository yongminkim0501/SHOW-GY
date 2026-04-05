import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from chatbot.langchain_service.repos.ranking_repo import reciprocal_rank_fusion, rerank_by_jina


# ──────────────────────────────────────────────
# RRF (순수 함수 — mock 불필요)
# ──────────────────────────────────────────────

class TestReciprocalRankFusion:
    def test_single_list(self):
        """단일 리스트 입력 시 순서 유지."""
        urls = ["https://a.com", "https://b.com", "https://c.com"]
        result = reciprocal_rank_fusion(urls)
        assert result == urls

    def test_duplicate_url_boosted(self, sample_google_links, sample_naver_links):
        """양쪽 엔진에 모두 있는 URL이 상위로 올라가야 함."""
        result = reciprocal_rank_fusion(sample_google_links, sample_naver_links)
        # google-2는 Google 2위 + Naver 2위 → 가장 높은 RRF 점수
        assert result[0] == "https://example.com/google-2"

    def test_deduplication(self, sample_google_links, sample_naver_links):
        """중복 URL이 제거되어야 함."""
        result = reciprocal_rank_fusion(sample_google_links, sample_naver_links)
        assert len(result) == len(set(result))

    def test_trailing_slash_normalization(self):
        """URL 끝의 슬래시가 정규화되어야 함."""
        list_a = ["https://a.com/"]
        list_b = ["https://a.com"]
        result = reciprocal_rank_fusion(list_a, list_b)
        assert len(result) == 1

    def test_empty_lists(self):
        """빈 리스트 입력 시 빈 결과."""
        result = reciprocal_rank_fusion([], [])
        assert result == []

    def test_one_empty_one_full(self):
        """한쪽만 결과가 있어도 동작."""
        urls = ["https://a.com", "https://b.com"]
        result = reciprocal_rank_fusion(urls, [])
        assert len(result) == 2
        assert result[0] == "https://a.com"  # 1위가 가장 높은 점수

    def test_three_lists(self):
        """3개 이상의 랭킹 리스트도 지원."""
        list_a = ["https://a.com", "https://b.com"]
        list_b = ["https://b.com", "https://c.com"]
        list_c = ["https://c.com", "https://a.com"]
        result = reciprocal_rank_fusion(list_a, list_b, list_c)
        # a, b, c 모두 2개 리스트에 등장 → 순위 합산으로 결정
        assert set(result) == {"https://a.com", "https://b.com", "https://c.com"}


# ──────────────────────────────────────────────
# Jina Reranker (API mock)
# ──────────────────────────────────────────────

class TestRerankerByJina:
    @pytest.mark.asyncio
    async def test_rerank_success(self, sample_rerank_results):
        """정상 응답 시 결과 반환."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"results": sample_rerank_results}

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_response

        with patch("chatbot.langchain_service.repos.ranking_repo.get_http_client", return_value=mock_client):
            result = await rerank_by_jina(
                query="테스트 쿼리",
                documents=["문서1", "문서2", "문서3", "문서4", "문서5"],
                top_n=4,
            )

        assert len(result) == 4
        assert result[0]["index"] == 2
        assert result[0]["score"] == 0.95

    @pytest.mark.asyncio
    async def test_rerank_empty_documents(self):
        """빈 문서 리스트 시 빈 결과."""
        result = await rerank_by_jina(query="테스트", documents=[], top_n=3)
        assert result == []

    @pytest.mark.asyncio
    async def test_rerank_api_error(self):
        """API 에러 시 빈 리스트 반환 (graceful degradation)."""
        mock_response = MagicMock()
        mock_response.status_code = 500
        mock_response.text = "Internal Server Error"

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_response

        with patch("chatbot.langchain_service.repos.ranking_repo.get_http_client", return_value=mock_client):
            result = await rerank_by_jina(
                query="테스트",
                documents=["문서1", "문서2"],
                top_n=2,
            )

        assert result == []

    @pytest.mark.asyncio
    async def test_rerank_network_exception(self):
        """네트워크 예외 시 빈 리스트 반환."""
        mock_client = AsyncMock()
        mock_client.post.side_effect = Exception("Connection timeout")

        with patch("chatbot.langchain_service.repos.ranking_repo.get_http_client", return_value=mock_client):
            result = await rerank_by_jina(
                query="테스트",
                documents=["문서1"],
                top_n=1,
            )

        assert result == []
