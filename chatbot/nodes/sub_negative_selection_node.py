from typing import List
from langchain_core.runnables import RunnableConfig

from chatbot.langchain_service.tools.negative_selection_tool import (
    get_original_data, check_document_by_main_topic
)
from chatbot.states.state import NegativeState

def check_main_topic_node(state: NegativeState, config = RunnableConfig):
    redis_client = config["configurable"].get("redis_client")
    original_document_list: List[str] = get_original_data(
        redis_original_key = state.redis_original_key, redis_client = redis_client
    ) # redis에 저장된 문장 단위 문서 가져오기(원본) -> 전체 문서 데이터를 미리 해시 테이블 형태로 저장해두고 가져옴
    negative_sentence_by_main_topic: dict = check_document_by_main_topic(
        main_topic = state.main_topic_sentence, original_document = original_document_list
    ) # 나중에 부정문 등이 추가 될 경우 여기서 선정한 부정문과 겹칠 수 있기 때문에 이에 대한 중복 제거 로직 필요
    '''
    응답 dict구조
    {
           "negative_id": ["부정문의 인덱스 번호",]
           "negative_sentence": ["부정문의 실제 문장",]
           "negative_reason": ["부정문의 선택 이유",]
    }
    '''
    # negative_reason의 경우 지금 당장은 사용하지 않지만, 부정문을 수정하는 로직에서는 사용할 것으로 추정
    negative_id_list, negative_sentence_list = negative_sentence_by_main_topic["negative_id"], negative_sentence_by_main_topic["negative_sentence"]

    update_data = {
        "final_response": {
            "negative_id_list":negative_id_list,
            "negative_sentence_list":negative_sentence_list
        }
    }
    return update_data