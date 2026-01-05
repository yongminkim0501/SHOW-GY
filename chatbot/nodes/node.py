from langchain_core.runnables import RunnableConfig

from chatbot.prompts.prompt import decision_prompt
from chatbot.states.state import RouteDecision, LangGraphState
from chatbot.config.llm import fast_model
from schemas.schema import CheckBanListResponse
from chatbot.langchain_service.tools import first_start_call,check_ban_list

# 로직 점검 및 내부 개발 시, 노드에 정의된 로직 기준으로 확인하기
'''
initial_state = {
        "data": data,
        "query": query,
        "iteration_count": 0,
    }
-> Initial state 구조 ... data를 뭐를 하려고 했더라... -> 필요한 가?
'''
# 1. 모든 노드를 async def로 변경
async def dispatcher_node(state: LangGraphState):
    query = state.query

    prompt = decision_prompt

    chain = prompt | fast_model
    # 2. invoke 대신 ainvoke 사용 및 await 추가
    response: RouteDecision = await chain.ainvoke({"input": query})

    decision = response.content.strip()
    update_data = {
        "classification" : decision
    }
    print(f"🤖 Dispatcher 판단 결과: {decision}")
    return update_data

async def light_weight_llm_node(state: LangGraphState, config: RunnableConfig):
    redis_client = config["configurable"].get("redis_client")

    # 3. 내부 툴 호출 시 await 추가
    redis_approach_key = await first_start_call(document=state.data, redis_client = redis_client)
    update_data = {
        "data": "", # Redis/State 호환성을 위해 None 대신 빈 문자열
        "iteration_count": state.iteration_count + 1,  # 기존 필드 값 변경
        "redis_original_key": redis_approach_key,  # 새 필드 값 추가
    }
    return update_data

async def topic_extract_node(state: LangGraphState, config: RunnableConfig):
    '''
    주제문 검색을 위한 예시 연결 코드
    '''
    return {"response": str}

async def selection_negative_sentence_node(state: LangGraphState, config: RunnableConfig):
    db = config["configurable"].get("db")
    # 여기는 사실상 개발 안됨
    # 4. DB 조회 툴 호출 시 await 추가
    ban_list_response: CheckBanListResponse = await check_ban_list(user_name = state.approve_user, db = db)

    # State 정의에 맞춰 None 대신 빈 값으로 처리 (Redis 에러 방지)
    ban_word_data = ban_list_response.ban_word if ban_list_response.ban_word is not None else []
    ban_context_data = ban_list_response.ban_context if ban_list_response.ban_context is not None else ""

    # ban과 주제문을 기반으로 부정문 선정 코드 추가 필요 -> LLM 응답을 Structure 형태로 반환하게 설정하여 하기
    return {"final_response": "진행 예정"}

async def heavy_weight_llm_node(state: LangGraphState, config: RunnableConfig):
    print("✏️ 2차 LLM 노드 진입 (수정 로직)")
    # Pydantic 모델 속성 직접 접근
    return {"iteration_count": state.iteration_count + 1}

async def exception_node(state: LangGraphState, config: RunnableConfig):
    print("🚫 예외 처리 노드 진입")
    return {} # None 대신 빈 딕셔너리 반환