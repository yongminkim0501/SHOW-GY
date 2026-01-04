from chatbot.states.state import LangGraphState

'''
실제 사용 시 전부 수정해야 함
'''

def transform_to_sub(state: LangGraphState)->dict:
    # 메인 State에서 서브 그래프에 필요한 데이터만 추출해서 dict로 반환
    # 예: 메인의 query를 서브의 search_query로 매핑
    return {
        "search_query": state.query,
        "iter":0,
        "redis_document_id":state.redis_original_key
        # MainTopicState 필드에 맞춰서 구성
    }

# 2. 서브 State -> 메인 State 변환 함수
def transform_from_sub(state: dict):
    # 서브 그래프의 최종 결과물 중 메인 State에 저장할 것만 추출
    # state는 서브 그래프의 최종 결과(dict/BaseModel)입니다.
    if isinstance(state, dict):
        final_data = state.get("final_response")
    else:
        final_data = getattr(state, "final_response", None)

    return {
        "extract_topic": final_data,
    }

def transform_main_to_negative(state: LangGraphState)->dict:
    redis_original_key = state.get("redis_original_key")
    return {
        "redis_original_key": redis_original_key
    }

def transform_main_from_negative(state: dict):
    # 부정문을 선정한 후 사용자 피드백 진행
    # 만약 사용자가 부정문을 제외시키고 싶은 파트가 있다면, 부정문 태그 제거 및 해당 파트는 따로 예외 노드에서 구현
    # 일단 여기서 할 부분은 negative에서 결정된 부정문 태그 노드를 반환해주는 것
    final_data = state.get("final_response")
    return {
        "final_response": final_data
    }

def transform_negative_to_edit(state: LangGraphState)->dict:
    negative_initial_state = state.get("final_response")
    update_data = {
        "redis_original_key" : state.get("redis_original_key"),
        "negative_dict_list" : negative_initial_state
    }
    return update_data

def transform_main_from_edit(state: dict)->dict:
    update_data = {
        "final_response": state.get("final_edit_response")
    }
    return update_data

def transform_main_to_exception(state: LangGraphState)->dict:
    update_data = {

    }
    return update_data

def transform_main_from_exception(state: dict)-> dict:
    update_data = {

    }
    return update_data