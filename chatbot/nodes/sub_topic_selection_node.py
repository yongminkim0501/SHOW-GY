import asyncio

from langchain_core.runnables import RunnableConfig

from chatbot.states.state import MainTopicState
from chatbot.langchain_service.repos import get_document_as_sentence_list
from chatbot.langchain_service.repos.jina_reranker import rerank_search_results
from chatbot.langchain_service.tools.input_document_rag_tool import (
    extract_input_document_seed_texts,
    has_input_documents,
    retrieve_input_document_context,
)
from chatbot.langchain_service.tools import (
    get_naver_list, get_google_list, generate_main_topic_sentence,
    extract_final_response_sentence_candidate, generate_search_query,
    get_url_content_by_jina, get_data_in_jina_list
)


# 1. 모든 노드를 async def로 변경
async def generate_query_node(state: MainTopicState, config: RunnableConfig) -> dict:
    print("검색어 생성 노드 시작")
    redis_client = config["configurable"].get("redis_client")

    try:
        document_data = await get_document_as_sentence_list(
            redis_key=state.redis_original_id, redis_client=redis_client
        )
    except Exception:
        document_data = []
    # 입력 문서가 있으면 그 첫 시드 텍스트도 검색어 생성 컨텍스트에 추가
    document_data.extend(extract_input_document_seed_texts(state.input_docs))
    query_for_search = (state.search_query or state.query or "").strip() if hasattr(state, "query") else (state.search_query or "")
    try:
        query_response: str = await generate_search_query(document=document_data, query=query_for_search)
    except Exception:
        query_response = query_for_search or "문서 요약"

    return {"search_query": query_response}


async def parallel_search_node(state: MainTopicState):
    """외부 검색(네이버/구글/Jina) 실패 시 빈 리스트로 넘겨 문서만으로 주제문 생성 가능하게 함."""
    print("각 검색 엔진으로 검색 진행")
    generated_search_query = state.search_query or ""

    response_content_list = []
    reference_sources: list[dict] = []  # 프론트 참고자료 탭으로 전달
    try:
        google_response_data, naver_response_data = await asyncio.gather(
            get_google_list(query=generated_search_query),
            get_naver_list(query=generated_search_query),
            return_exceptions=True,
        )
        # Google: dict 리스트 (title, link, snippet), Naver: str 리스트 (link만)
        google_results = google_response_data if isinstance(google_response_data, list) else []
        naver_links = naver_response_data if isinstance(naver_response_data, list) else []

        # Jina Reranker v3로 Google 검색 결과 재정렬 (상위 3개)
        if google_results:
            google_results = await rerank_search_results(
                query=generated_search_query,
                search_results=google_results,
                top_n=3,
            )

        # ─── 참고자료 sources 수집 (URL/title/snippet) ─────────
        for item in google_results[:5]:
            if isinstance(item, dict) and item.get("link"):
                reference_sources.append({
                    "source": "google",
                    "url": item.get("link"),
                    "title": item.get("title") or "",
                    "snippet": item.get("snippet") or "",
                })
        for link in naver_links[:5]:
            if isinstance(link, str) and link:
                reference_sources.append({
                    "source": "naver",
                    "url": link,
                    "title": "",
                    "snippet": "",
                })

        google_links = [item.get("link") for item in google_results if isinstance(item, dict) and item.get("link")]

        google_jina_data, naver_jina_data = await asyncio.gather(
            get_url_content_by_jina(link_list=google_links[:3]),
            get_url_content_by_jina(link_list=naver_links[:3]),
            return_exceptions=True,
        )
        google_jina_data = google_jina_data if isinstance(google_jina_data, list) else []
        naver_jina_data = naver_jina_data if isinstance(naver_jina_data, list) else []

        # Jina가 반환한 title/url로 reference_sources 보강 (snippet은 content[:200])
        for jr in (google_jina_data + naver_jina_data):
            if isinstance(jr, dict) and jr.get("url"):
                # 이미 같은 URL이 있으면 title/snippet 보강만
                existing = next((r for r in reference_sources if r.get("url") == jr.get("url")), None)
                if existing:
                    if not existing.get("title") and jr.get("title"):
                        existing["title"] = jr.get("title")
                    if not existing.get("snippet") and jr.get("content"):
                        existing["snippet"] = (jr.get("content") or "")[:200]

        results = await asyncio.gather(
            get_data_in_jina_list(jina_response_list=google_jina_data),
            get_data_in_jina_list(jina_response_list=naver_jina_data),
            return_exceptions=True,
        )
        response_list = []
        for r in results:
            response_list.extend(r if isinstance(r, list) else [])

        response_content_list = [
            item.get("content") for item in response_list
            if isinstance(item, dict) and item.get("content")
        ]
    except Exception:
        response_content_list = []

    return {"main_topic": response_content_list, "reference_sources": reference_sources}


async def input_document_node(state: MainTopicState):
    """
    사용자가 함께 보낸 긴 문서를 chunk로 나눈 뒤,
    질의와 가장 관련 있는 근거 구간만 retrieval하여 주제문 생성에 사용한다.
    """
    print("입력 문서를 RAG로 검색하여 주제문 생성 근거를 준비")
    retrieval_query = (state.search_query or state.query or "").strip() or "문서 핵심 주제"
    retrieved_context = await retrieve_input_document_context(
        state.input_docs,
        query=retrieval_query,
    )
    if not retrieved_context:
        return {"main_topic": state.main_topic if isinstance(state.main_topic, list) else []}

    existing_context = state.main_topic if isinstance(state.main_topic, list) else []
    return {"main_topic": existing_context + retrieved_context}


async def topic_generation_node(state: MainTopicState, config: RunnableConfig):
    print("검색 병렬 처리 값과 입력 문서 분석을 통하여 프롬프트 입력하여"
          " llm을 통하여 주제문 5가지 생성")
    redis_client = config["configurable"].get("redis_client")
    main_topic = state.main_topic

    # Redis 및 LLM 주제문 생성부 비동기 처리
    document_data = await get_document_as_sentence_list(
        redis_key=state.redis_original_id, redis_client=redis_client
    )

    # LLM 호출은 토큰 한도/네트워크 등으로 실패할 수 있음 — 워크플로우는 종료시키되
    # 사용자에게는 친화적 메시지로 안내
    try:
        generate_response = await generate_main_topic_sentence(
            main_topic=main_topic,
            document_data=document_data,
            style_directive=getattr(state, "style_directive", "") or "",
        )
        final_response_list_dict = await extract_final_response_sentence_candidate(
            generate_response
        )
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(
            f"[topic_generation_node] 주제문 생성 실패: {type(e).__name__}: {e}"
        )
        # 빈 리스트로 마무리 — 상위 노드가 final_response를 보고 안내 분기
        final_response_list_dict = []

    update_data = {
        "final_response": final_response_list_dict
    }
    return update_data


async def input_document_dispatcher_node(state: MainTopicState):
    has_input_docs = has_input_documents(state.input_docs)
    update_data = {
        "needs_pass": True,
        "has_input_docs": has_input_docs
    }
    return update_data