import httpx
from typing import List, Dict, Any

from core.config import settings

JINA_RERANK_URL = "https://api.jina.ai/v1/rerank"


async def rerank_search_results(
    query: str,
    search_results: List[Dict[str, Any]],
    top_n: int = 3,
) -> List[Dict[str, Any]]:
    """Jina Reranker v3로 검색 결과를 관련도 순으로 재정렬.

    Args:
        query: 사용자 검색 쿼리
        search_results: 검색 결과 리스트 (각 항목에 title, link, snippet 등)
        top_n: 상위 N개 반환

    Returns:
        관련도 순으로 정렬된 상위 N개 검색 결과
    """
    if not search_results or not query:
        return search_results[:top_n]

    # 검색 결과에서 reranking용 텍스트 생성
    documents = []
    for item in search_results:
        if isinstance(item, dict):
            text = f"{item.get('title', '')} {item.get('snippet', '')}".strip()
            if not text:
                text = item.get("link", "")
            documents.append(text)
        elif isinstance(item, str):
            documents.append(item)
        else:
            documents.append(str(item))

    if not documents:
        return search_results[:top_n]

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                JINA_RERANK_URL,
                json={
                    "model": "jina-reranker-v3",
                    "query": query,
                    "documents": documents,
                    "top_n": top_n,
                },
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {settings.JINA_API_KEY}",
                },
            )

            if response.status_code != 200:
                print(f"[Reranker] API 에러: {response.status_code}")
                return search_results[:top_n]

            result = response.json()
            ranked_results = result.get("results", [])

            # 원본 검색 결과를 reranking 순서대로 재정렬
            reranked = []
            for item in ranked_results:
                idx = item.get("index", 0)
                if 0 <= idx < len(search_results):
                    reranked.append(search_results[idx])

            return reranked

    except Exception as e:
        print(f"[Reranker] 요청 실패: {e}")
        return search_results[:top_n]
