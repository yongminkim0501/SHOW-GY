from pydantic import Literal

from chatbot.prompts.prompt import decision_prompt
from chatbot.states.state import LangGraph_State, RouteDecision
from chatbot.config.llm import fast_model
from chatbot.langchain_service.tools.tool import extract_topic, save_data_in_redis
from core.interface import AbstractCacheClient


def dispatcher_node(state: LangGraph_State):
    query = state["query"]

    prompt = decision_prompt

    chain = prompt | fast_model
    response:RouteDecision = chain.invoke({"input": query})

    decision = response.content.strip()

    print(f"🤖 Dispatcher 판단 결과: {decision}")
    return {"classification": decision}

def first_llm_node(state: LangGraph_State, redis_client:AbstractCacheClient):
    redis_approach_key, check_bool = save_data_in_redis(document=state["query"], redis_client=redis_client)
    if not check_bool:
        raise
    update_data = {
        "iteration_count": state.get("iteration_count", 0) + 1,  # 기존 필드 값 변경
        "redis_original_key": redis_approach_key,  # 새 필드 값 추가
        "query": None  # 이미 redis에 저장을 완료했기 때문에 데이터 값을 갖고 다닐 필요 없음, Redis 키 값으로 대체 가능
    }
    print("✅ 1차 LLM 노드 진입 (평가 로직) -> 디버깅 용")
    return update_data

def topic_extract_node(state: LangGraph_State, redis_client: AbstractCacheClient):
    extract_topic_data = extract_topic(redis_key = state["redis_original_key"], redis_client = redis_client)
    update_data = {
        "extract_topic" : extract_topic_data
    }
    return update_data

def second_llm_node(state: LangGraph_State):
    print("✏️ 2차 LLM 노드 진입 (수정 로직)")
    return {"iteration_count": state.get("iteration_count", 0) + 1}

def exception_node(state: LangGraph_State):
    print("🚫 예외 처리 노드 진입")
    return None