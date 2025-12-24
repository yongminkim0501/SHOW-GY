from typing import Literal

from chatbot.states.state import LangGraph_State

def decide_route(state: LangGraph_State) -> Literal["light_weight_llm", "heavy_weight_llm", "exception"]:
    decision = state["classification"]

    if "FIRST" in decision:
        return "light_weight_llm"
    elif "SECOND" in decision:
        return "heavy_weight_llm"
    else:
        return "exception"