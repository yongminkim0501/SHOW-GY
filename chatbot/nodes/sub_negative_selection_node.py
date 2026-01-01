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
    check_document_by_main_topic(main_topic = state.main_topic_sentence, original_document = original_document_list)
