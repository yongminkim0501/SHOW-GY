from typing import Literal
from langgraph.constants import Send

from chatbot.states.state import LangGraph_State, MainTopicState

def decide_route(state: LangGraph_State) -> Literal["light_weight_llm", "heavy_weight_llm", "exception"]:
    decision = state["classification"]

    if "FIRST" in decision:
        return "light_weight_llm"
    elif "SECOND" in decision:
        return "heavy_weight_llm"
    else:
        return "exception"

def conditional_input_document_route(state: MainTopicState) -> str:
    if state.has_input_docs:
        return "input_document"
    return "skip_to_next"
