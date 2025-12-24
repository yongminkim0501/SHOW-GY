from pydantic import Literal

from langchain_core.runnables import RunnableConfig

from core.config import settings
from chatbot.prompts.prompt import decision_prompt
from chatbot.states.state import LangGraph_State, RouteDecision
from chatbot.config.llm import fast_model
from schemas.schema import Check_Ban_List_Response
from chatbot.langchain_service.tools.tool import extract_topic, first_start_call, get_google_search_site_list, \
    check_ban_list, get_url_content

'''
initial_state = {
        "data": data,
        "query": query,
        "iteration_count": 0,
    }
    
-> Initial state 구조 ... data를 뭐를 하려고 했더라... -> 필요한 가?
'''
def dispatcher_node(state: LangGraph_State):
    query = state["query"]

    prompt = decision_prompt

    chain = prompt | fast_model
    response:RouteDecision = chain.invoke({"input": query})

    decision = response.content.strip()

    print(f"🤖 Dispatcher 판단 결과: {decision}")
    return {"classification": decision}

def light_weight_llm_node(state: LangGraph_State, config = RunnableConfig):
    redis_client = config["configurable"].get("redis_client")

    redis_approach_key = first_start_call(document=state["data"], redis_client = redis_client)
    update_data = {
        "data": None,
        "iteration_count": state.get("iteration_count", 0) + 1,  # 기존 필드 값 변경
        "redis_original_key": redis_approach_key,  # 새 필드 값 추가
    }
    return update_data

def topic_extract_node(state: LangGraph_State, config = RunnableConfig):
    '''
    주제문 검색을 위한 예시 연결 코드
    '''
    redis_client = config["configurable"].get("redis_client")
    response = extract_topic(query = state["query"], redis_client = redis_client)
    return {"response":response}

def selection_negative_sentence_node(state: LangGraph_State, config = RunnableConfig):
    db = config["configurable"].get("db")
    ban_list_response: Check_Ban_List_Response = check_ban_list(user_name = state["approve_user"], db = db)

    ban_word_data = ban_list_response.ban_word if ban_list_response.ban_word is not None else None
    ban_context_data = ban_list_response.ban_context if ban_list_response.ban_context is not None else None

    # ban과 주제문을 기반으로 부정문 선정 코드 추가 필요 -> LLM 응답을 Structure 형태로 반환하게 설정하여 하기

def heavy_weight_llm_node(state: LangGraph_State, config = RunnableConfig):
    print("✏️ 2차 LLM 노드 진입 (수정 로직)")
    return {"iteration_count": state.get("iteration_count", 0) + 1}

def exception_node(state: LangGraph_State, config = RunnableConfig):
    print("🚫 예외 처리 노드 진입")
    return None

def google_search_node(state: LangGraph_State, config: RunnableConfig):
    redis_client = config["configurable"].get("redis_client") # 사용에 대해서는 일단 보류
    '''
    구글 검색을 위한 노드로 구글 검색 서비스 코드 연결 예시 코드
    '''
    response = get_google_search_site_list(query = state["query"],
                                url = settings.GOOGLE_SEARCH_URL,
                                key = settings.GOOGLE_SEARCH_API_KEY,
                                engine_id = settings.GOOGLE_SEARCH_ENGINE_ID
                                )

    title_list = []
    link_list = []

    for item in response.get('items', []):
        title = item["title"]
        link = item["link"]
        title_list.append(title)
        link_list.append(link)

    get_url_content(title_list = title_list, link_list = link_list)

    prompt = decision_prompt
    chain = prompt | fast_model

    return response