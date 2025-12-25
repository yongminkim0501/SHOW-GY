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

def conditional_rag_route(state: MainTopicState) -> Union[str, List[Send]]:
    """조건에 따라 0개, 1개, 또는 2개 노드 실행"""

    # 케이스 1: 둘 다 실행 (병렬)
    if state.needs_both:
        return [
            Send("internal_document_select", state),
            Send("input_document", state)
        ]

    # 케이스 2: 내부 문서만
    elif state.has_internal_docs:
        return "internal_document_select"

    # 케이스 3: 입력 문서만
    elif state.has_input_docs:
        return "input_document"

    # 케이스 4: 둘 다 스킵 (다음 노드로 직접)
    else:
        return "skip_to_next"
