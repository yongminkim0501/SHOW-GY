from typing import Literal
from langgraph.constants import Send

from chatbot.states.state import LangGraphState, MainTopicState, NegativeState

def decide_route(state: LangGraphState) -> Literal["light_weight_llm", "heavy_weight_llm", "exception"]:
    if state.f_word_check : return "exception"
    if not state.input_check: return "exception"
    decision = state.classification

    if "FIRST" or "SECOND" in decision:
        return "light_weight_llm"
    else:
        return "exception"

def conditional_input_document_route(state: MainTopicState) -> str:
    # 실제 구현은 잘 안되어있어서 이 부분 새로 만들어야 함
    if state.has_input_docs:
        return "input_document"
    return "skip_to_next"

def selection_route(state: LangGraphState)->str:
    return state.action

def topic_selection_route(state: LangGraphState)->str:
    if state.action == "selection_negative_node": # 만약 하나를 골랐다면, 그 주제문 선정 완료
        return "selection_negative_node"
    return "exception" # 만약 하나를 고르지 않고 새로운 요청을 했을 경우 다시

def negative_selection_route(state: NegativeState)->str:
    if state.action == "":
        return "edit_document_node"
    return "exception"

def first_decide_route(state: LangGraphState) -> str:
    if state.input_check == True and state.f_word_check == True :
        return "light_weight_llm"
    return "exception"