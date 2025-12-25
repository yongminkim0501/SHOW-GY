from typing import Literal, Union, List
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

def conditional_input_document_route(state: MainTopicState) -> Union[str, List[Send]]:
    if state.has_input_docs:
        return "input_document"

    return "skip_to_next"
"
