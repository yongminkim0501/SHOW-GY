from typing import List

from langchain_core.runnables import RunnableConfig

from chatbot.states.state import MainTopicState
from chatbot.langchain_service.repos import get_redis_data
from chatbot.langchain_service.tools import (
    get_naver_list, get_google_list, generate_main_topic_sentence,
    extract_final_response_sentence_candidate, generate_search_query,
    get_url_content_by_jina, get_data_in_jina_list
)


# 1. 모든 노드를 async def로 변경
async def generate_query_node(state: MainTopicState, config: RunnableConfig) -> dict:
    print("검색어 생성 노드 시작")
    redis_client = config["configurable"].get("redis_client")

    # 데이터 조회 함수를 비동기(await)로 호출
    document_data = await get_redis_data(key=state.redis_document_id, redis_client=redis_client)

    # 검색어 생성 도구 호출 (LLM 접근 시 ainvoke 등을 사용할 수 있도록 await 추가)
    query_response: str = await generate_search_query(document=document_data, query=state.search_query)

    update_data = {
        "search_query": query_response
    }

    return update_data


async def parallel_search_node(state: MainTopicState):
    print("각 검색 엔진으로 검색 진행")
    generated_search_query = state.search_query

    # 검색 엔진 API 호출부 비동기 처리
    google_response_data: List = await get_google_list(
        query=generated_search_query
    )
    naver_response_data: List[str] = await get_naver_list(query=generated_search_query)

    # Jina 등 외부 서비스 호출부 비동기 처리
    google_jina_data: List[dict] = await get_url_content_by_jina(link_list=google_response_data[:1])
    naver_jina_data: List[dict] = await get_url_content_by_jina(link_list=naver_response_data[:1])

    # 리스트 가공 함수가 비동기인 경우 대비하여 await 적용
    response_list: List[dict] = await get_data_in_jina_list(
        jina_response_list=google_jina_data) + await get_data_in_jina_list(jina_response_list=naver_jina_data)

    response_content_list = []
    for item in response_list:
        content = item.get("content")
        response_content_list.append(content)

    update_data = {
        "main_topic": response_content_list
    }

    return update_data


async def input_document_node(state: MainTopicState):
    print("입력 문서 RAG를 통하여 LLM 입력 데이터로 처리")
    return {}  # None 대신 빈 딕셔너리 반환 권장


async def topic_generation_node(state: MainTopicState, config: RunnableConfig):
    print("검색 병렬 처리 값과 입력 문서 분석을 통하여 프롬프트 입력하여"
          " llm을 통하여 주제문 5가지 생성")
    redis_client = config["configurable"].get("redis_client")
    main_topic = state.main_topic

    # Redis 및 LLM 주제문 생성부 비동기 처리
    document_data = await get_redis_data(key=state.redis_document_id, redis_client=redis_client)
    generate_response = await generate_main_topic_sentence(main_topic=main_topic, document_data=document_data)

    # 데이터 추출 가공부 비동기 처리
    final_response_list_dict = await extract_final_response_sentence_candidate(generate_response)

    update_data = {
        "final_response": final_response_list_dict
    }
    return update_data


async def input_document_dispatcher_node(state: MainTopicState):
    update_data = {
        "needs_pass": True,
        "has_input_docs": False
    }
    return update_data