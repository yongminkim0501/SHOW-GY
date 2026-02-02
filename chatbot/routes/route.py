from typing import Literal
from langgraph.constants import Send

from chatbot.states.state import LangGraphState, MainTopicState, NegativeState

def decide_route(state: LangGraphState) -> Literal["MAIN_TOPIC","NEGATIVE_SELECTION","EDIT_DOCUMENT","EXCEPTION","RESPONSE"]:
    if state.f_word_check : return "EXCEPTION"
    if not state.input_check: return "EXCEPTION"
    decision = state.classification
    return decision

def conditional_input_document_route(state: MainTopicState) -> str:
    # 실제 구현은 잘 안되어있어서 이 부분 새로 만들어야 함
    if state.has_input_docs:
        return "input_document"
    return "skip_to_next"

def dispatcher_router(state: LangGraphState):
    if state.response_type:
        return "RESPONSE"
    if state.classification == "EXCEPTION" or state.f_word_check or not state.input_check:
        return "EXCEPTION"
    # 사용자 선택 후 재진입 시 action 우선 분기 (classification보다 먼저)
    if state.action == "main_topic":
        return "MAIN_TOPIC"
    if state.action == "negative_selection":
        return "NEGATIVE_SELECTION"
    if state.action == "edit_document":
        return "EDIT_DOCUMENT"
    # 첫 요청 시 LLM이 classification만 채우고 action은 비어 있음 → classification으로 분기
    if state.classification == "MAIN_TOPIC":
        return "MAIN_TOPIC"
    if state.classification == "NEGATIVE_SELECTION":
        return "NEGATIVE_SELECTION"
    if state.classification == "EDIT_DOCUMENT":
        return "EDIT_DOCUMENT"
    return "RESPONSE"