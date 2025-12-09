from typing import Literal

from chatbot.states.state import LangGraph_State

def decide_route(state: LangGraph_State) -> Literal["first_llm", "second_llm", "exception"]:
    decision = state["classification"]

    if "FIRST" in decision:
        return "first_llm"
    elif "SECOND" in decision:
        return "second_llm"
    else:
        return "exception"