from chatbot.states.state import MainTopicState
from chatbot.langchain_service.tools.tool import generate_search_query
from chatbot.langchain_service.tools.redis_common_repo import hget_redis_data
from langchain_core.runnables import RunnableConfig

def generate_query_node(state: MainTopicState, redis_document_id, config: RunnableConfig)->dict:
    redis_client = config["configurable"].get("redis_client")                                        # redis에 저장된 문서 가져오기 / redis 문서 저장은 First llm 으로 판별되어 첫 노드로 움직였을 때 저장됨
    document_data = hget_redis_data(key = redis_document_id, redis_client = redis_client)            # 그렇기 때문에 redis에 저장된 문서를 가져옴 (조금 더 고도화 필요)
    query_response: str = generate_search_query(document=document_data, query=state["search_query"]) # 해당 redis에서 뽑은 데이터와 state에 저장된 query문을 함수로 넘김
                                                                                                     # 함수를 통하여 fast_model에 접근시켜 네이버 및 구글에 검색 시킬 query문을 생성함 (프롬프트 작업 필요)
    update_data = {
        "search_query": query_response
    }

    return update_data

def parallel_search_node(state: MainTopicState):
    print("검색 병렬 처리 / 네이버 5개, 구글 5개")

    return None

def input_document_node(state: MainTopicState):
    print("입력 문서 RAG를 통하여 LLM 입력 데이터로 처리")
    return None

def topic_generation_node(state: MainTopicState):
    print("검색 병렬 처리 값과 입력 문서 분석을 통하여 프롬프트 입력하여"
          " llm을 통하여 주제문 5가지 생성")
    return None




