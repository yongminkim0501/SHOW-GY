from chatbot.langchain_service.tools import *
from chatbot.states.state import LangGraphState

async def f_word_filter_node(state: LangGraphState):
    query = state.query or ""

    # 1. 하드코딩 욕설 체크
    f_word_flag = f_word_filtering(query=query)

    # 2. 팀장 등록 금칙어 체크 (백엔드에서 전달받은 ban_word_list 기반)
    ban_word_list = state.ban_word_list or []
    ban_flag, detected = ban_word_filtering(query=query, ban_word_list=ban_word_list)

    return {
        "f_word_check": f_word_flag or ban_flag,
        "ban_word_check": ban_flag,
    }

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
