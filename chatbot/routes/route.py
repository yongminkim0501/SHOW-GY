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
        return "response"
    if state.classification == "exception" or state.f_word_check or state.input_check:
        return "exception"
    if state.action == "main_topic":
        return "main_topic"
    if state.action == "negative_selection":
        return "negative_selection"
    if state.action == "edit_document":
        return "edit_document"
    return "response"