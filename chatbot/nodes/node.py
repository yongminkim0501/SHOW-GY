from pydantic import Literal

from chatbot.prompts.prompt import decision_prompt
from chatbot.states.state import LangGraph_State, RouteDecision
from chatbot.core.llm import fast_model


def dispatcher_node(state: LangGraph_State):
    query = state["query"]

    prompt = decision_prompt

    chain = prompt | fast_model
    response:RouteDecision = chain.invoke({"input": query})

    decision = response.content.strip()

    print(f"🤖 Dispatcher 판단 결과: {decision}")
    return {"classification": decision}

def first_llm_node(state: LangGraph_State):
    print("✅ 1차 LLM 노드 진입 (평가 로직)")
    return {"iteration_count": state.get("iteration_count", 0) + 1}

def second_llm_node(state: LangGraph_State):
    print("✏️ 2차 LLM 노드 진입 (수정 로직)")
    return {"iteration_count": state.get("iteration_count", 0) + 1}

def exception_node(state: LangGraph_State):
    print("🚫 예외 처리 노드 진입")
    return None