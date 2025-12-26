from typing import Literal
from langgraph.constants import Send

from chatbot.states.state import LangGraphState, MainTopicState

def decide_route(state: LangGraphState) -> Literal["light_weight_llm", "heavy_weight_llm", "exception"]:
    decision = state["classification"]

    if "FIRST" in decision:
        return "light_weight_llm"
    elif "SECOND" in decision:
        return "heavy_weight_llm"
    else:
        return "exception"

def conditional_input_document_route(state: MainTopicState) -> str:
    # 실제 구현은 잘 안되어있어서 이 부분 새로 만들어야 함
    if state.has_input_docs:
        return "input_document"
    return "skip_to_next"
