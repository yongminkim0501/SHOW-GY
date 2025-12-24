from pydantic import Literal

from langchain_core.runnables import RunnableConfig

from core.config import settings
from chatbot.prompts.prompt import decision_prompt, google_search_prompt
from chatbot.states.state import LangGraph_State, RouteDecision
from chatbot.config.llm import fast_model
from schemas.schema import Check_Ban_List_Response, CrawlingDataList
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

    link_list = []

    for item in response.get('items', []):
        link = item["link"]
        link_list.append(link)

    crawling_response_by_link : CrawlingDataList = get_url_content(
        link_list = link_list
    )
    # crawling_response_by_link에는 title, paragraphs, content 3가지 요소 담김

    data = {
        "title": str,
        "content": str
    }
    # 데이터 스키마 자체에서 paragraphs를 제거하고 사용해도 괜찮지만, 혹시나 사용할 수 있다고 생각해서 일단 보류

    crawled_data = []

    for crawling_data in crawling_response_by_link:
        title = crawling_data["title"]
        content = crawling_data["content"]

        data["title"] = title
        data["content"] = content

        crawled_data.append(data)

    prompt = google_search_prompt

    chain = prompt | fast_model

    llm_response = chain.invoke({
        "crawled_data": crawled_data,
        "user_query": state["query"]
        # -> 이 부분은 수정해야 함 | query에 대한 제어 필요, 단순히 query가 아님
    })

    return llm_response