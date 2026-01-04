from langchain_core.runnables import RunnableConfig

from chatbot.prompts.prompt import decision_prompt
from chatbot.states.state import RouteDecision, LangGraphState
from chatbot.config.llm import fast_model
from schemas.schema import CheckBanListResponse
from chatbot.langchain_service.tools.tool import first_start_call, \
    check_ban_list
# 로직 점검 및 내부 개발 시, 노드에 정의된 로직 기준으로 확인하기
'''
initial_state = {
        "data": data,
        "query": query,
        "iteration_count": 0,
    }
-> Initial state 구조 ... data를 뭐를 하려고 했더라... -> 필요한 가?
'''
def dispatcher_node(state: LangGraphState):
    query = state.query

    prompt = decision_prompt

    chain = prompt | fast_model
    response:RouteDecision = chain.invoke({"input": query})

    decision = response.content.strip()
    update_data = {
        "classification" : decision
    }
    print(f"🤖 Dispatcher 판단 결과: {decision}")
    return update_data

def light_weight_llm_node(state: LangGraphState, config = RunnableConfig):
    redis_client = config["configurable"].get("redis_client")

    redis_approach_key = first_start_call(document=state.data, redis_client = redis_client)
    update_data = {
        "data": None,
        "iteration_count": state.iteration_count + 1,  # 기존 필드 값 변경
        "redis_original_key": redis_approach_key,  # 새 필드 값 추가
    }
    return update_data

def topic_extract_node(state: LangGraphState, config = RunnableConfig):
    '''
    주제문 검색을 위한 예시 연결 코드
    '''
    return {"response":str}

def selection_negative_sentence_node(state: LangGraphState, config = RunnableConfig):
    db = config["configurable"].get("db")
    # 여기는 사실상 개발 안됨
    ban_list_response: CheckBanListResponse = check_ban_list(user_name = state.approve_user, db = db)

    ban_word_data = ban_list_response.ban_word if ban_list_response.ban_word is not None else None
    ban_context_data = ban_list_response.ban_context if ban_list_response.ban_context is not None else None

    # ban과 주제문을 기반으로 부정문 선정 코드 추가 필요 -> LLM 응답을 Structure 형태로 반환하게 설정하여 하기

def heavy_weight_llm_node(state: LangGraphState, config = RunnableConfig):
    print("✏️ 2차 LLM 노드 진입 (수정 로직)")
    # 2차 llm 진입 노드이지만, 무조건 헤비 모델만을 다룬 다는 의미는 아님, 그냥 챗봇 서비스 상 두번째 문장 수정하는 로직으로 바로 넘어감 혹은 1차 수정 로직을 우회
    return {"iteration_count": state.get("iteration_count", 0) + 1}

def exception_node(state: LangGraphState, config = RunnableConfig):
    print("🚫 예외 처리 노드 진입")
    return None

def process_selection_node(state: LangGraphState):
    update_data = {
    }
    return update_data