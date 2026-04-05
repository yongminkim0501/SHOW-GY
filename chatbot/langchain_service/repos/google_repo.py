import httpx
from core.config import settings
from core.exceptions import GoogleAPIError, InternalServerErrorByGooglePart

GOOGLE_API_KEY = settings.GOOGLE_SEARCH_API_KEY
GOOGLE_ENGINE_ID = settings.GOOGLE_SEARCH_ENGINE_ID
GOOGLE_SEARCH_URL = settings.GOOGLE_SEARCH_URL


# 1. 함수 선언을 async def로 변경
async def get_google_search_site_list_repo(query: str) -> list[dict]:
    """Google Custom Search API 호출. 실패 시 빈 리스트 반환."""
    try:
        clean_query = query.replace("\n", " ").replace("**", "").strip()
        params = {
            "key": GOOGLE_API_KEY,
            "cx": GOOGLE_ENGINE_ID,
            "q": clean_query
        }

        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.get(GOOGLE_SEARCH_URL, params=params)

            if response.status_code != 200:
                print(f"[Google] API 에러: {response.status_code}")
                return []

            response_data = response.json()
            items = response_data.get("items")
            if not isinstance(items, list):
                return []
            # title, link, snippet 포함하여 반환 (reranking용)
            return [
                {"title": it.get("title", ""), "link": it.get("link", ""), "snippet": it.get("snippet", "")}
                for it in items if isinstance(it, dict) and it.get("link")
            ]

    except Exception as e:
        print(f"[Google] 요청 실패: {e}")
        return []