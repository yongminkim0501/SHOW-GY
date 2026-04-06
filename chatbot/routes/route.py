from typing import Literal

from chatbot.states.state import LangGraphState, MainTopicState


def decide_route(state: LangGraphState) -> Literal["MAIN_TOPIC", "NEGATIVE_SELECTION", "EDIT_DOCUMENT", "EXCEPTION", "RESPONSE"]:
    if state.f_word_check:
        return "EXCEPTION"
    if not state.input_check:
        return "EXCEPTION"
    return state.classification


def conditional_input_document_route(state: MainTopicState) -> str:
    # 내부 문서 RAG 분기는 아직 미구현이라 현재는 플래그만 보고 통과시킨다.
    if state.has_input_docs:
        return "input_document"
    return "skip_to_next"


def dispatcher_router(state: LangGraphState):
    if state.response_type:
        return "RESPONSE"
    if state.classification == "EXCEPTION" or state.f_word_check or not state.input_check:
        return "EXCEPTION"
    if state.action == "main_topic":
        return "MAIN_TOPIC"
    if state.action == "negative_selection":
        return "NEGATIVE_SELECTION"
    if state.action == "edit_document":
        return "EDIT_DOCUMENT"
    if state.classification == "MAIN_TOPIC":
        return "MAIN_TOPIC"
    if state.classification == "NEGATIVE_SELECTION":
        return "NEGATIVE_SELECTION"
    if state.classification == "EDIT_DOCUMENT":
        return "EDIT_DOCUMENT"
    return "RESPONSE"
