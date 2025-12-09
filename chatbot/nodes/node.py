from pydantic import Literal

from chatbot.prompts.prompt import decision_prompt
from chatbot.states.state import LangGraph_State, RouteDecision
from chatbot.config.llm import fast_model
from chatbot.langchain_service.tools.tool import extract_topic, save_data_in_redis, check_ban_list
from core.interface import AbstractCacheClient, AbstractLLMRepository


def dispatcher_node(state: LangGraph_State):
    query = state["query"]

    prompt = decision_prompt

    chain = prompt | fast_model
    response:RouteDecision = chain.invoke({"input": query})

    decision = response.content.strip()

    print(f"🤖 Dispatcher 판단 결과: {decision}")
    return {"classification": decision}

def first_llm_node(state: LangGraph_State, redis_client:AbstractCacheClient):
    redis_approach_key = save_data_in_redis(document=state["data"], redis_client=redis_client)
    update_data = {
        "data": None,
        "iteration_count": state.get("iteration_count", 0) + 1,  # 기존 필드 값 변경
        "redis_original_key": redis_approach_key,  # 새 필드 값 추가
    }
    print("1차 LLM 노드 진입 (평가 로직) -> 디버깅 용")
    return update_data

def topic_extract_node(state: LangGraph_State, redis_client: AbstractCacheClient):
    extract_data = extract_topic(
        query = state["query"],
        redis_key = state["redis_original_key"],
        redis_client = redis_client
    )

    update_data = {
        "extract_topic" : extract_data.topic,
        "approver": extract_data.approve_user
    }
    print("메인 토픽 선정 노드 진입 -> 디버깅 용")
    return update_data

def selection_negative_sentence_node(user_name: str, state: LangGraph_State, db: AbstractLLMRepository):
    check_ban_list(user_name = user_name, repo = db)

def second_llm_node(state: LangGraph_State):
    print("✏️ 2차 LLM 노드 진입 (수정 로직)")
    return {"iteration_count": state.get("iteration_count", 0) + 1}

def exception_node(state: LangGraph_State):
    print("🚫 예외 처리 노드 진입")
    return None