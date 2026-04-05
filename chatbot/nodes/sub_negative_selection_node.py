from typing import List
from langchain_core.runnables import RunnableConfig

from chatbot.langchain_service.tools import (
    get_original_data, check_document_by_main_topic
)
from chatbot.langchain_service.repos.redis_common_repo import get_document_as_sentence_list

from chatbot.states.state import NegativeState


# 1. 노드 함수를 async def로 변경
async def check_main_topic_node(state: NegativeState, config: RunnableConfig):
    redis_client = config["configurable"].get("redis_client")

    original_document_list: List[str] = await get_document_as_sentence_list(
        redis_key=state.redis_original_id,
        redis_client=redis_client
    )
    print(f"[부정문] check_main_topic_node: redis_original_id={state.redis_original_id!r}, 문서 문장 수={len(original_document_list)}, main_topic(앞80자)={(state.main_topic or '')[:80]!r}")

    # 3. LLM 또는 분석 도구를 비동기(await)로 호출
    negative_sentence_by_main_topic: dict = await check_document_by_main_topic(
        main_topic=state.main_topic, original_document=original_document_list
    )
    print(f"[부정문] check_document_by_main_topic 반환: type={type(negative_sentence_by_main_topic).__name__}, keys={list(negative_sentence_by_main_topic.keys()) if isinstance(negative_sentence_by_main_topic, dict) else 'N/A'}")
    if isinstance(negative_sentence_by_main_topic, dict):
        nid_len = len(negative_sentence_by_main_topic.get("negative_id") or [])
        nsen_len = len(negative_sentence_by_main_topic.get("negative_sentence") or [])
        print(f"[부정문]   negative_id 개수={nid_len}, negative_sentence 개수={nsen_len}")

    '''
    응답 dict구조
    {
           "negative_id": ["부정문의 인덱스 번호",]
           "negative_sentence": ["부정문의 실제 문장",]
           "negative_reason": ["부정문의 선택 이유",]
    }
    '''

    negative_id_list = negative_sentence_by_main_topic.get("negative_id") or []
    negative_sentence_list = negative_sentence_by_main_topic.get("negative_sentence") or []
    negative_sentence_reason = ["주제문과 맞지 않은 내용"] * len(negative_id_list)

    update_data = {
        "redis_original_id": state.redis_original_id,  # transform_main_from_negative에서 사용
        "final_response": {
            "negative_id_list": negative_id_list,
            "negative_sentence_list": negative_sentence_list,
            "negative_sentence_reason": negative_sentence_reason
        }
    }
    return update_data