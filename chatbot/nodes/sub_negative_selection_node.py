from typing import List
from langchain_core.runnables import RunnableConfig

from chatbot.langchain_service.tools import (
    get_original_data, check_document_by_main_topic
)
from chatbot.states.state import NegativeState


# 1. 노드 함수를 async def로 변경
async def check_main_topic_node(state: NegativeState, config: RunnableConfig):
    redis_client = config["configurable"].get("redis_client")

    # 2. Redis 데이터 조회 도구를 비동기(await)로 호출
    original_document_list: List[str] = await get_original_data(
        redis_original_key=f"hash:{state.redis_original_key}", redis_client=redis_client
    )

    # 3. LLM 또는 분석 도구를 비동기(await)로 호출
    negative_sentence_by_main_topic: dict = await check_document_by_main_topic(
        main_topic=state.main_topic_sentence, original_document=original_document_list
    )

    '''
    응답 dict구조
    {
           "negative_id": ["부정문의 인덱스 번호",]
           "negative_sentence": ["부정문의 실제 문장",]
           "negative_reason": ["부정문의 선택 이유",]
    }
    '''

    negative_id_list = negative_sentence_by_main_topic["negative_id"]
    negative_sentence_list = negative_sentence_by_main_topic["negative_sentence"]

    update_data = {
        "final_response": {
            "negative_id_list": negative_id_list,
            "negative_sentence_list": negative_sentence_list
        }
    }
    return update_data