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
        "redis_original_id": redis_original_key  # NegativeState는 redis_original_id 필드 사용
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
    if isinstance(state.final_response, dict):
        # negative_selection_node에서 반환한 구조에 맞춰 접근
        negative_data = state.final_response.get("negative_sentence_list", [])
        # 만약 중첩 구조라면 처리
        if not negative_data and isinstance(state.final_response.get("final_response"), dict):
            negative_data = state.final_response.get("final_response", {}).get("negative_sentence_list", [])
        negative_sentences = negative_data
    else:
        negative_sentences = []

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
    # 서브 그래프 결과에서 err_msg 추출
    if isinstance(state, dict):
        err_msg = state.get("err_msg", "예외가 발생했습니다.")
        # 주제문 데이터가 보존되었는지 확인
        preserved_final_response = state.get("preserved_final_response")
        has_topics = state.get("has_topics", False)
    else:
        err_msg = getattr(state, "err_msg", "예외가 발생했습니다.")
        preserved_final_response = getattr(state, "preserved_final_response", None)
        has_topics = getattr(state, "has_topics", False)
    
    # 주제문이 있으면 주제문을 우선 표시
    if has_topics and preserved_final_response:
        update_data = {
            "final_response": preserved_final_response,
            "response_type": "selection_main_topic"  # 주제문이 있으면 주제문으로 표시
        }
    else:
        update_data = {
            "final_response": err_msg,
            "response_type": "exception"
        }
    return update_data
