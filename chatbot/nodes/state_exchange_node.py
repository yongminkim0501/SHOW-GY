from chatbot.states.state import LangGraphState, ExceptionState, NegativeState


async def transform_to_sub(state: LangGraphState) -> dict:
    # 메인 State에서 서브 그래프에 필요한 데이터만 추출해서 dict로 반환
    return {
        "query" : state.query,
        "redis_original_id" : state.redis_original_key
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
        "response_type": "selection_main_topic",
        "final_response": final_data,
    }

async def transform_main_to_negative(state: LangGraphState) -> dict:
    redis_original_key = state.redis_original_key
    return {
        "main_topic": state.main_topic,
        "redis_original_key": redis_original_key
    }

async def transform_main_from_negative(state: NegativeState) -> dict:
    # state가 dict인 경우를 대비해 .get() 사용 (dict는 .get 사용 가능)
    final_data = state.get("final_response") if isinstance(state, dict) else getattr(state, "final_response", None)
    return {
        "response_type": "selection_negative_sentence",
        "final_response": final_data
    }

'''
---------------------------------------------------------
'''

async def transform_negative_to_edit(state: LangGraphState) -> dict:
    # 1. 원본 데이터 확보 (메인 State)
    original_key = state.redis_original_key
    # final_response 주머니 안에 들어있는 실제 문장 리스트 추출
    negative_sentences = state.final_response.get("negative_sentence_list", [])

    # 2. 서브 그래프 규격(EditState)에 맞춰 매핑
    # 여기서의 Key값들이 서브 그래프의 필드명과 1:1로 매칭되어야 함
    mapping_result = {
        "redis_original_key": original_key,  # 필드명 일치 필수
        "negative_sentence_list": negative_sentences  # 필드명 일치 필수
    }
    return mapping_result

async def transform_main_from_edit(state: dict) -> dict:
    # 서브 그래프 결과(state)에서 편집된 응답 추출
    final_edit = state.get("final_edit_response") if isinstance(state, dict) else getattr(state, "final_edit_response", None)
    update_data = {
        "response_type": "final_edit",
        "final_response": final_edit
    }
    return update_data

async def transform_main_to_exception(state: LangGraphState) -> dict:
    update_data = {
        "f_word_check": state.f_word_check,
        "input_check": state.input_check
    }
    return update_data

async def transform_main_from_exception(state: dict) -> dict:
    update_data = {
        "final_response": state.err_msg
    }
    return update_data
