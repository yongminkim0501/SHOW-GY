from typing import List

from langchain_core.runnables import RunnableConfig

from core.config import settings
from schemas.schema import CrawlingDataList
from chatbot.states.state import MainTopicState, LangGraph_State
from chatbot.langchain_service.tools.tool import generate_search_query, get_naver_list, get_google_search_site_list, \
    get_url_content_by_soup, get_crawled_data, generate_main_topic_sentence
from chatbot.langchain_service.tools.redis_common_repo import hget_redis_data
# 로직 점검 및 내부 개발 시, 노드에 정의된 로직 기준으로 확인하기

def generate_query_node(state: MainTopicState, redis_document_id, config: RunnableConfig)->dict:
    redis_client = config["configurable"].get("redis_client")                                        # redis에 저장된 문서 가져오기 / redis 문서 저장은 First llm 으로 판별되어 첫 노드로 움직였을 때 저장됨
    document_data = hget_redis_data(key = redis_document_id, redis_client = redis_client)            # 그렇기 때문에 redis에 저장된 문서를 가져옴 (조금 더 고도화 필요)
    query_response: str = generate_search_query(document=document_data, query=state["search_query"]) # 해당 redis에서 뽑은 데이터와 state에 저장된 query문을 함수로 넘김
                                                                                                     # 함수를 통하여 fast_model에 접근시켜 네이버 및 구글에 검색 시킬 query문을 생성함 (프롬프트 작업 필요)
    update_data = {
        "search_query": query_response
    }

    return update_data

def parallel_search_node(state: MainTopicState, main_state: LangGraph_State):
    generated_search_query = state["search_query"]
    google_response_data: dict = get_google_search_site_list(
        query = main_state["query"],
        url = settings.GOOGLE_SEARCH_URL,
        key = settings.GOOGLE_SEARCH_API_KEY,
        engine_id = settings.GOOGLE_SEARCH_ENGINE_ID
    )
    # 지금 노드에 로직 상으로 묶어 놓기는 하였지만, 일부로 묶어 뒀기 때문에 로직 분리하며 데이터 직렬화와 로직 수정 필요
    naver_response_data: List[str] = get_naver_list(query = generated_search_query)

    google_crawled_data : CrawlingDataList = get_url_content_by_soup(link_list = google_response_data)
    naver_crawled_data : CrawlingDataList = get_url_content_by_soup(link_list = naver_response_data)

    response_list = get_crawled_data(crawled_response=google_crawled_data) + get_crawled_data(crawled_response=naver_crawled_data)

    update_data = {
        "main_topic" : response_list
    }

    return update_data

def input_document_node(state: MainTopicState): # Node 하나 추가하여 입력 데이터 중에 입력 문서가 있을 경우 호출 하도록 수정 해야 함
    print("입력 문서 RAG를 통하여 LLM 입력 데이터로 처리")
    '''
    여기에 입력 문서 분리 코드 필요 (함수 필요)
    '''
    return None

def topic_generation_node(state: MainTopicState, document_id, config = RunnableConfig):
    print("검색 병렬 처리 값과 입력 문서 분석을 통하여 프롬프트 입력하여"
          " llm을 통하여 주제문 5가지 생성")
    redis_client = config["configurable"].get("redis_client")
    main_topic = state["main_topic"]
    document_data = hget_redis_data(key=document_id, redis_client=redis_client)
    generate_response = generate_main_topic_sentence(main_topic=main_topic, document_data=document_data)
    update_data = {
        "main_topic" : generate_response
    }
    return update_data




