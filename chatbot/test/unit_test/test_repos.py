import pytest
from unittest.mock import AsyncMock, patch, MagicMock

from chatbot.langchain_service.repos.google_repo import get_google_search_site_list_repo
from chatbot.langchain_service.repos.naver_repo import get_naver_list_repo
from chatbot.langchain_service.repos.jina_reader_repo import get_jina_data


# ──────────────────────────────────────────────
# Google Repo
# 변경사항: httpx.AsyncClient 직접 사용, 에러 시 빈 리스트 반환,
#           반환 타입 list[dict] (title, link, snippet)
# ──────────────────────────────────────────────

class TestGoogleRepo:
    @pytest.mark.asyncio
    async def test_success(self):
        """정상 응답 시 title/link/snippet dict 리스트 반환."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "items": [
                {"link": "https://example.com/1", "title": "결과1", "snippet": "설명1"},
                {"link": "https://example.com/2", "title": "결과2", "snippet": "설명2"},
            ]
        }

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)

        with patch("chatbot.langchain_service.repos.google_repo.httpx.AsyncClient", return_value=mock_client):
            result = await get_google_search_site_list_repo("테스트 쿼리")

        assert len(result) == 2
        assert result[0]["link"] == "https://example.com/1"
        assert result[0]["title"] == "결과1"
        assert result[0]["snippet"] == "설명1"

    @pytest.mark.asyncio
    async def test_no_items(self):
        """items 없는 응답 시 빈 리스트."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {}

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)

        with patch("chatbot.langchain_service.repos.google_repo.httpx.AsyncClient", return_value=mock_client):
            result = await get_google_search_site_list_repo("없는 검색어")

        assert result == []

    @pytest.mark.asyncio
    async def test_api_error_returns_empty(self):
        """HTTP 에러 시 빈 리스트 반환 (더 이상 예외를 발생시키지 않음)."""
        mock_response = MagicMock()
        mock_response.status_code = 403
        mock_response.text = "Forbidden"

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)

        with patch("chatbot.langchain_service.repos.google_repo.httpx.AsyncClient", return_value=mock_client):
            result = await get_google_search_site_list_repo("테스트")

        assert result == []

    @pytest.mark.asyncio
    async def test_query_cleaned(self):
        """줄바꿈과 ** 문자가 제거된 쿼리로 호출."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"items": []}

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)

        with patch("chatbot.langchain_service.repos.google_repo.httpx.AsyncClient", return_value=mock_client):
            await get_google_search_site_list_repo("**테스트\n쿼리**")

        called_params = mock_client.get.call_args
        query_param = called_params.kwargs.get("params", called_params[1].get("params", {}))
        assert "\n" not in query_param["q"]
        assert "**" not in query_param["q"]


# ──────────────────────────────────────────────
# Naver Repo
# 변경사항: httpx.AsyncClient 직접 사용, 에러 시 빈 리스트 반환,
#           반환 타입 list[str]
# ──────────────────────────────────────────────

class TestNaverRepo:
    @pytest.mark.asyncio
    async def test_success(self):
        """정상 응답 시 link 리스트 반환."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "items": [
                {"link": "https://blog.naver.com/1"},
                {"link": "https://blog.naver.com/2"},
            ]
        }

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)

        with patch("chatbot.langchain_service.repos.naver_repo.httpx.AsyncClient", return_value=mock_client):
            result = await get_naver_list_repo("테스트 쿼리")

        assert len(result) == 2
        assert result[0] == "https://blog.naver.com/1"

    @pytest.mark.asyncio
    async def test_no_items_returns_empty(self):
        """items 없는 응답 시 빈 리스트 반환 (더 이상 예외를 발생시키지 않음)."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"total": 0}

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)

        with patch("chatbot.langchain_service.repos.naver_repo.httpx.AsyncClient", return_value=mock_client):
            result = await get_naver_list_repo("없는 검색어")

        assert result == []

    @pytest.mark.asyncio
    async def test_api_error_returns_empty(self):
        """HTTP 에러 시 빈 리스트 반환 (더 이상 예외를 발생시키지 않음)."""
        mock_response = MagicMock()
        mock_response.status_code = 429

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)

        with patch("chatbot.langchain_service.repos.naver_repo.httpx.AsyncClient", return_value=mock_client):
            result = await get_naver_list_repo("테스트")

        assert result == []


# ──────────────────────────────────────────────
# Jina Reader Repo
# 변경사항: httpx.AsyncClient 직접 사용, 개별 URL 실패 시 나머지 계속 처리,
#           타임아웃 25초
# ──────────────────────────────────────────────

class TestJinaReaderRepo:
    @pytest.mark.asyncio
    async def test_success(self):
        """정상 응답 시 JSON 리스트 반환."""
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {"title": "제목", "content": "본문", "url": "https://example.com"}

        mock_client = AsyncMock()
        mock_client.get.return_value = mock_response
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)

        with patch("chatbot.langchain_service.repos.jina_reader_repo.httpx.AsyncClient", return_value=mock_client):
            result = await get_jina_data(["https://example.com/1", "https://example.com/2"])

        assert len(result) == 2

    @pytest.mark.asyncio
    async def test_partial_failure(self):
        """일부 URL 실패 시 성공한 것만 반환."""
        success_response = MagicMock()
        success_response.status_code = 200
        success_response.json.return_value = {"title": "제목", "content": "본문"}

        fail_response = MagicMock()
        fail_response.status_code = 500
        fail_response.text = "Server Error"

        mock_client = AsyncMock()
        mock_client.get.side_effect = [success_response, fail_response, success_response]
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)

        with patch("chatbot.langchain_service.repos.jina_reader_repo.httpx.AsyncClient", return_value=mock_client):
            result = await get_jina_data(["https://a.com", "https://b.com", "https://c.com"])

        assert len(result) == 2  # 3개 중 2개 성공

    @pytest.mark.asyncio
    async def test_empty_urls(self):
        """빈 URL 리스트 시 빈 결과."""
        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)

        with patch("chatbot.langchain_service.repos.jina_reader_repo.httpx.AsyncClient", return_value=mock_client):
            result = await get_jina_data([])
        assert result == []

    @pytest.mark.asyncio
    async def test_all_fail(self):
        """전체 실패 시 빈 리스트."""
        fail_response = MagicMock()
        fail_response.status_code = 403
        fail_response.text = "Forbidden"

        mock_client = AsyncMock()
        mock_client.get.return_value = fail_response
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)

        with patch("chatbot.langchain_service.repos.jina_reader_repo.httpx.AsyncClient", return_value=mock_client):
            result = await get_jina_data(["https://a.com", "https://b.com"])

        assert result == []
