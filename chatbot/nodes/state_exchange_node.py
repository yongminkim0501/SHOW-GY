from chatbot.states.state import LangGraphState, MainTopicState

'''
실제 사용 시 전부 수정해야 함
'''

def transform_to_sub(state: LangGraphState)->dict:
    # 메인 State에서 서브 그래프에 필요한 데이터만 추출해서 dict로 반환
    # 예: 메인의 query를 서브의 search_query로 매핑
    return {
        "search_query": state.get("user_query"),
        "main_topic": None,
        "iter":0,
        "redis_document_id":state.get("redis_original_key")
        # MainTopicState 필드에 맞춰서 구성
    }

# 2. 서브 State -> 메인 State 변환 함수
def transform_from_sub(state: MainTopicState):
    # 서브 그래프의 최종 결과물 중 메인 State에 저장할 것만 추출
    # state는 서브 그래프의 최종 결과(dict/BaseModel)입니다.
    return {
        "extract_topic": state.get("main_topic"),
    }