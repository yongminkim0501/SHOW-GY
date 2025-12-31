from typing import List

from langchain_core.runnables import RunnableConfig

from chatbot.states.state import MainTopicState
from chatbot.langchain_service.repos.redis_common_repo import get_redis_data
from chatbot.langchain_service.tools.main_topic_tool import (get_naver_list, get_google_list, generate_main_topic_sentence,
                                                             extract_final_response_sentence_candidate,generate_search_query, get_url_content_by_jina, get_data_in_jina_list)

def generate_query_node(state: MainTopicState, config: RunnableConfig)->dict:
    print("검색어 생성 노드 시작")
    redis_client = config["configurable"].get("redis_client")                                        # redis에 저장된 문서 가져오기 / redis 문서 저장은 First llm 으로 판별되어 첫 노드로 움직였을 때 저장됨
    #document_data = hget_redis_data(key = state.redis_document_id, redis_client = redis_client)            # 그렇기 때문에 redis에 저장된 문서를 가져옴 (조금 더 고도화 필요)
    document_data = get_redis_data(key=state.redis_document_id, redis_client=redis_client)
    query_response: str = generate_search_query(document=document_data, query=state.search_query) # 해당 redis에서 뽑은 데이터와 state에 저장된 query문을 함수로 넘김
                                                                                                     # 함수를 통하여 fast_model에 접근시켜 네이버 및 구글에 검색 시킬 query문을 생성함 (프롬프트 작업 필요)
    update_data = {
        "search_query": query_response # 네이버, 구글 검색 엔진에 들어갈 검색어
    }

    return update_data

def parallel_search_node(state: MainTopicState):
    print("각 검색 엔진으로 검색 진행")
    generated_search_query = state.search_query

    google_response_data: List = get_google_list(
        query = generated_search_query
    )
    print(f"google_response_data : {google_response_data}")
    naver_response_data: List[str] = get_naver_list(query = generated_search_query)
    print(f"naver_response_data : {naver_response_data}")

    google_jina_data : List[dict] = get_url_content_by_jina(link_list = google_response_data[:1])
    naver_jina_data : List[dict] = get_url_content_by_jina(link_list = naver_response_data[:1])
    print(f"google_jina_data: {google_jina_data}")
    print(f"naver_jina_data: {naver_jina_data}")

    response_list : List[dict] = get_data_in_jina_list(jina_response_list=google_jina_data) + get_data_in_jina_list(jina_response_list=naver_jina_data)
    response_content_list = [] # 메모리 낭비, 코드 낭비인 거 알지만 url 등을 추가적으로 사용할 수 있을 거 같아서
                               # 바로 연결하지 않고 분리하여 코드 작성
    for item in response_list:
        content = item.get("content")
        response_content_list.append(content)

    update_data = {
        "main_topic" : response_content_list
    }

    return update_data

def input_document_node(state: MainTopicState): # Node 하나 추가하여 입력 데이터 중에 입력 문서가 있을 경우 호출 하도록 수정 해야 함
    print("입력 문서 RAG를 통하여 LLM 입력 데이터로 처리")
    '''
    여기는 RAG를 사용하거나, 입력 문서를 분석해서 해야 함
    여기에 입력 문서 분리 코드 필요 (함수 필요)
    '''
    return None

def topic_generation_node(state: MainTopicState, config = RunnableConfig):
    print("검색 병렬 처리 값과 입력 문서 분석을 통하여 프롬프트 입력하여"
          " llm을 통하여 주제문 5가지 생성")
    redis_client = config["configurable"].get("redis_client")
    main_topic = state.main_topic
    document_data = get_redis_data(key=state.redis_document_id, redis_client=redis_client)
    generate_response = generate_main_topic_sentence(main_topic=main_topic, document_data=document_data)
    final_response_list_dict = extract_final_response_sentence_candidate(generate_response)
    update_data = {
        "final_response" : final_response_list_dict
    }
    return update_data

def input_document_dispatcher_node(state: MainTopicState):
    update_data = {
        "needs_pass": True,
        "has_input_docs": False
    }
    return update_data