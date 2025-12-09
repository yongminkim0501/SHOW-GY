from pydantic import Literal

from chatbot.prompts.prompt import decision_prompt
from chatbot.states.state import LangGraph_State, RouteDecision
from chatbot.config.llm import fast_model
from chatbot.langchain_service.tools.tool import extract_topic, save_data_in_redis, check_ban_list
from core.interface import AbstractCacheClient, AbstractLLMRepository
from schemas.schema import Check_Ban_List_Response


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

def selection_negative_sentence_node(state: LangGraph_State, db: AbstractLLMRepository):
    ban_list_response: Check_Ban_List_Response = check_ban_list(user_name = state["approve_user"], repo = db)

    ban_word_data = ban_list_response.ban_word if ban_list_response.ban_word is not None else None
    ban_context_data = ban_list_response.ban_context if ban_list_response.ban_context is not None else None

    # ban과 주제문을 기반으로 부정문 선정 코드 추가 필요 -> LLM 응답을 Structure 형태로 반환하게 설정하여 하기

def second_llm_node(state: LangGraph_State):
    print("✏️ 2차 LLM 노드 진입 (수정 로직)")
    return {"iteration_count": state.get("iteration_count", 0) + 1}

def exception_node(state: LangGraph_State):
    print("🚫 예외 처리 노드 진입")
    return None