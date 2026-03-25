from chatbot.langchain_service.tools import *
from chatbot.states.state import LangGraphState

async def f_word_filter_node(state: LangGraphState):
    query = state.query
    filter_check = f_word_filtering(query = query)

    if filter_check :
        update_data = {
            "f_word_check" : True
        }
    else :
        update_data = {
            "f_word_check" : False
        }
    return update_data

async def first_query_direction_check_node(state: LangGraphState):
    # 기존 세션에서 이미 input_check가 True로 설정된 경우 스킵 (세션 내 대화형 메시지 허용)
    if state.input_check:
        return {}

    query = state.query

    reference_embedding = default_embedding()
    user_query_embedding = get_embedding(query)
    cos_value = get_max_cos_operation(
        user_input_embedding=user_query_embedding,
        reference_embedding=reference_embedding
    )
    threshold_check = compare_threshold(score = cos_value)
    update_data = {
        "input_check": threshold_check
    }
    return update_data
