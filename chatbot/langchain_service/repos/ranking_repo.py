import logging
from typing import List

from core.config import settings
from core.http_client import get_http_client

logger = logging.getLogger(__name__)

RRF_K = 60  # Reciprocal Rank Fusion 표준 상수


def reciprocal_rank_fusion(
    *rank_lists: List[str],
    k: int = RRF_K,
) -> List[str]:
    """
    여러 검색엔진의 랭킹 리스트를 RRF로 통합.
    각 리스트는 순위 순서대로 정렬된 URL 리스트.
    반환: RRF 점수 내림차순 URL 리스트.
    """
    scores: dict[str, float] = {}

    for rank_list in rank_lists:
        for rank, url in enumerate(rank_list, start=1):
            normalized = url.rstrip("/")
            scores[normalized] = scores.get(normalized, 0.0) + 1.0 / (k + rank)

    sorted_urls = sorted(scores, key=scores.get, reverse=True)  # type: ignore
    logger.info("RRF 통합: %d개 고유 URL, 상위 점수=%.4f", len(sorted_urls), scores[sorted_urls[0]] if sorted_urls else 0)

    # 메트릭: RRF 점수 분포의 엔트로피
    try:
        from chatbot.metrics import track_search
        rrf_scores = [scores[u] for u in sorted_urls]
        track_search("rrf", len(sorted_urls), rrf_scores)
    except Exception:
        pass

    return sorted_urls


async def rerank_by_jina(
    query: str,
    documents: List[str],
    top_n: int = 4,
) -> List[dict]:
    """
    Jina Reranker API로 쿼리 대비 문서 관련성 재랭킹.
    반환: [{"index": int, "score": float}, ...] top_n개.
    """
    if not documents:
        return []

    client = get_http_client()
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {settings.JINA_API_KEY}",
    }
    payload = {
        "model": "jina-reranker-v2-base-multilingual",
        "query": query,
        "documents": documents,
        "top_n": top_n,
        "return_documents": False,
    }

    try:
        response = await client.post(
            "https://api.jina.ai/v1/rerank",
            json=payload,
            headers=headers,
            timeout=15.0,
        )
        if response.status_code != 200:
            logger.warning("Jina Reranker error: %d - %s", response.status_code, response.text)
            return []

        data = response.json()
        results = data.get("results", [])
        logger.info("Jina Reranker: %d개 결과 반환, 최고 점수=%.4f", len(results), results[0]["score"] if results else 0)

        # 메트릭: reranker 점수 분포 엔트로피
        try:
            from chatbot.metrics import track_search
            rerank_scores = [r["score"] for r in results if "score" in r]
            track_search("jina_reranker", len(results), rerank_scores)
        except Exception:
            pass

        return results

    except Exception as e:
        logger.error("Jina Reranker 호출 실패: %s", e)
        return []
