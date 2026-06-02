"""
외부 검색 도구.

dispatcher 가 "최근 동향", "관련 연구", "외부 자료", "참고할 만한 사례" 등을 사용자가 요청한 경우 호출.
Google + Naver 검색 → Jina 로 본문 추출 → state.reference_sources 채움 + ToolMessage 로 검색 요약 반환.
dispatcher 는 다음 iter 에서 reference_sources 를 system prompt 컨텍스트로 보고 자연어 응답 작성.

reference_sources 는 final state 에 그대로 흘러가 backend → frontend "참고자료" 탭에 표시.
"""
import asyncio
import logging
from typing import Annotated

from langchain_core.tools import tool, InjectedToolCallId
from langchain_core.messages import ToolMessage
from langgraph.types import Command

from chatbot.langchain_service.tools.main_topic_tool import (
    get_google_list,
    get_naver_list,
    get_url_content_by_jina,
)

logger = logging.getLogger(__name__)


@tool
async def external_search_tool(
    search_query: str,
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command:
    """외부 웹에서 정보를 검색해 참고자료를 수집한다.

    사용자가 *문서 외부의 정보/사례/연구/동향*을 알려달라고 요청한 경우 호출.
    트리거 예: "관련 연구 찾아줘", "최근 동향", "외부 사례", "참고할 만한 자료".

    Args:
        search_query: 한국어 검색 쿼리 (3-15단어). 사용자 발화에서 LLM 이 핵심 키워드만 추출해 전달.
    """
    query = (search_query or "").strip()
    if not query:
        return Command(update={
            "messages": [ToolMessage(
                "검색어가 비어 있어 외부 검색을 수행하지 못했습니다.",
                tool_call_id=tool_call_id, name="external_search_tool",
            )],
        })

    reference_sources: list[dict] = []
    snippet_summary_parts: list[str] = []

    try:
        google_results, naver_links = await asyncio.gather(
            get_google_list(query=query),
            get_naver_list(query=query),
            return_exceptions=True,
        )
        google_results = google_results if isinstance(google_results, list) else []
        naver_links = naver_links if isinstance(naver_links, list) else []

        # Google 결과 → reference_sources
        for item in google_results[:5]:
            if isinstance(item, dict) and item.get("link"):
                reference_sources.append({
                    "source": "google",
                    "url": item.get("link"),
                    "title": item.get("title") or "",
                    "snippet": item.get("snippet") or "",
                })
        # Naver 결과 → reference_sources
        for link in naver_links[:5]:
            if isinstance(link, str) and link:
                reference_sources.append({
                    "source": "naver",
                    "url": link,
                    "title": "",
                    "snippet": "",
                })

        # Jina 로 상위 링크 본문 가져와 title/snippet 보강 (snippet 비어있는 항목만)
        try:
            top_links = [r["url"] for r in reference_sources[:6] if r.get("url")]
            jina_data = await get_url_content_by_jina(link_list=top_links)
            if isinstance(jina_data, list):
                for jr in jina_data:
                    if not isinstance(jr, dict):
                        continue
                    target = next((r for r in reference_sources if r.get("url") == jr.get("url")), None)
                    if target:
                        if not target.get("title") and jr.get("title"):
                            target["title"] = jr["title"]
                        if not target.get("snippet") and jr.get("content"):
                            target["snippet"] = (jr["content"] or "")[:240]
        except Exception as e:
            logger.warning(f"[external_search] Jina 보강 실패 (계속 진행): {e}")
    except Exception as e:
        logger.error(f"[external_search] 검색 실패: {e}")
        return Command(update={
            "messages": [ToolMessage(
                f"외부 검색 중 오류가 발생했습니다: {e}. 가능한 범위에서 본문/일반 지식으로 답변하겠습니다.",
                tool_call_id=tool_call_id, name="external_search_tool",
            )],
        })

    # dispatcher 가 다음 iter 에서 자연어 응답 만들 때 활용할 컨텍스트 요약
    if not reference_sources:
        tool_msg_text = f"'{query}' 에 대한 외부 검색 결과가 없습니다. 본문 / 일반 지식으로 응답합니다."
    else:
        lines = [f"외부 검색 결과 {len(reference_sources)}건 수집 (참고자료 탭에 자동 등록):"]
        for i, r in enumerate(reference_sources[:5], 1):
            t = (r.get("title") or "(제목 없음)")[:80]
            s = (r.get("snippet") or "")[:160]
            lines.append(f"{i}. {t} — {s}")
        tool_msg_text = "\n".join(lines)

    logger.info(
        "[external_search] query=%r → sources=%d",
        query[:60], len(reference_sources),
    )

    return Command(update={
        "messages": [ToolMessage(
            tool_msg_text,
            tool_call_id=tool_call_id, name="external_search_tool",
        )],
        "reference_sources": reference_sources,
    })
