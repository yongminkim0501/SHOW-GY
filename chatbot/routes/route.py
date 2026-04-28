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
def dispatcher_router(state: LangGraphState):
    if state.response_type:
        return "RESPONSE"
    if state.classification == "EXCEPTION" or state.f_word_check or not state.input_check:
        return "EXCEPTION"
    # 사용자 선택 후 재진입 시 action 우선 분기 (classification보다 먼저)
    if state.action in ("main_topic", "selection_main_topic"):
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
