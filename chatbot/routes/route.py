from typing import Literal
from langgraph.constants import Send

from chatbot.states.state import LangGraphState, MainTopicState, NegativeState

def decide_route(state: LangGraphState) -> Literal["light_weight_llm", "heavy_weight_llm", "exception"]:
    decision = state.classification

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

def topic_selection_route(state: LangGraphState)->str:
    if state.selection_bool: # 만약 하나를 골랐다면, 그 주제문 선정 완료
        return "selection_negative_node"
    return "exception" # 만약 하나를 고르지 않고 새로운 요청을 했을 경우 다시

def negative_selection_route(state: NegativeState)->str:
    if state.negative_selection_bool:
        return "edit_document_node"
    return "exception"

def exception_route(state: LangGraphState) -> str:
    action = state.exception_next_action
    
    if action == "RESTART":
        return "light_weight_llm" # 다시 검색/분석 단계로 복귀
    elif action == "EDIT":
        return "heavy_weight_llm" # 수정 단계로 복귀
    else:
        return "end" # GENERAL이거나 알 수 없는 경우 종료 (답변은 node에서 생성됨)