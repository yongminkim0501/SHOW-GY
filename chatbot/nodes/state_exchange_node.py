from chatbot.states.state import LangGraphState

'''
실제 사용 시 전부 수정해야 함
'''

# 1. 모든 변환 함수를 async def로 변경
async def transform_to_sub(state: LangGraphState) -> dict:
    # 메인 State에서 서브 그래프에 필요한 데이터만 추출해서 dict로 반환
    return {
        "search_query": state.query,
        "iter": 0,
        "redis_document_id": state.redis_original_key
        # MainTopicState 필드에 맞춰서 구성
    }

# 2. 서브 State -> 메인 State 변환 함수
async def transform_from_sub(state: dict) -> dict:
    # 서브 그래프의 최종 결과물 중 메인 State에 저장할 것만 추출
    if isinstance(state, dict):
        # state.get() 대신 안전한 접근 또는 dict direct access
        final_data = state.get("final_response")
    else:
        final_data = getattr(state, "final_response", None)

    return {
        "extract_topic": final_data,
    }

async def transform_main_to_negative(state: LangGraphState) -> dict:
    redis_original_key = state.redis_original_key
    return {
        "redis_original_key": redis_original_key
    }

async def transform_main_from_negative(state: dict) -> dict:
    # state가 dict인 경우를 대비해 .get() 사용 (dict는 .get 사용 가능)
    final_data = state.get("final_response") if isinstance(state, dict) else getattr(state, "final_response", None)
    return {
        "final_response": final_data
    }

async def transform_negative_to_edit(state: LangGraphState) -> dict:
    negative_initial_state = state.final_response
    update_data = {
        "redis_original_key" : state.redis_original_key,
        "negative_sentence_list" : negative_initial_state.get("negative_sentence_list")
    }
    return update_data

async def transform_main_from_edit(state: dict) -> dict:
    # 서브 그래프 결과(state)에서 편집된 응답 추출
    final_edit = state.get("final_edit_response") if isinstance(state, dict) else getattr(state, "final_edit_response", None)
    update_data = {
        "final_response": final_edit
    }
    return update_data

async def transform_main_to_exception(state: LangGraphState) -> dict:
    update_data = {}
    return update_data

async def transform_main_from_exception(state: dict) -> dict:
    update_data = {}
    return update_data