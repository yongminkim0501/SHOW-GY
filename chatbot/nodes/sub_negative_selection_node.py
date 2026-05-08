import re
from typing import List
from langchain_core.runnables import RunnableConfig

from chatbot.langchain_service.tools import (
    check_document_by_main_topic
)
from chatbot.langchain_service.repos.redis_common_repo import get_document_as_sentence_list

from chatbot.states.state import NegativeState


def _ensure_list(value) -> list:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _normalize_sentence(value) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def _resolve_sentence_index(raw_id, raw_sentence, original_document_list: List[str]) -> int | None:
    if raw_id not in (None, ""):
        try:
            candidate_index = int(str(raw_id))
            if 0 <= candidate_index < len(original_document_list):
                return candidate_index
        except (TypeError, ValueError):
            pass

    normalized_sentence = _normalize_sentence(raw_sentence)
    if not normalized_sentence:
        return None

    for index, sentence in enumerate(original_document_list):
        if _normalize_sentence(sentence) == normalized_sentence:
            return index

    return None


def _normalize_negative_selection_result(
    llm_response,
    original_document_list: List[str],
) -> dict:
    if not isinstance(llm_response, dict):
        return {
            "negative_id_list": [],
            "negative_sentence_list": [],
            "negative_sentence_reason": [],
        }

    raw_ids = _ensure_list(llm_response.get("negative_id"))
    raw_sentences = _ensure_list(llm_response.get("negative_sentence"))
    raw_reasons = _ensure_list(llm_response.get("negative_reason"))
    max_length = max(len(raw_ids), len(raw_sentences), len(raw_reasons), 0)

    normalized_items: list[dict] = []
    seen_indices: set[int] = set()

    for idx in range(max_length):
        raw_id = raw_ids[idx] if idx < len(raw_ids) else None
        raw_sentence = raw_sentences[idx] if idx < len(raw_sentences) else ""
        resolved_index = _resolve_sentence_index(raw_id, raw_sentence, original_document_list)
        if resolved_index is None or resolved_index in seen_indices:
            continue

        seen_indices.add(resolved_index)
        raw_reason = raw_reasons[idx] if idx < len(raw_reasons) else ""
        normalized_reason = _normalize_sentence(raw_reason) or "주제문과 맞지 않은 내용"

        normalized_items.append(
            {
                "id": str(resolved_index),
                "sentence": original_document_list[resolved_index],
                "reason": normalized_reason,
            }
        )

    return {
        "negative_id_list": [item["id"] for item in normalized_items],
        "negative_sentence_list": [item["sentence"] for item in normalized_items],
        "negative_sentence_reason": [item["reason"] for item in normalized_items],
    }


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
    normalized_result = _normalize_negative_selection_result(
        negative_sentence_by_main_topic,
        original_document_list=original_document_list,
    )
    print(
        f"[부정문] 정규화 결과: ids={normalized_result['negative_id_list']}, "
        f"count={len(normalized_result['negative_sentence_list'])}"
    )

    '''
    응답 dict구조
    {
           "negative_id": ["부정문의 인덱스 번호",]
           "negative_sentence": ["부정문의 실제 문장",]
           "negative_reason": ["부정문의 선택 이유",]
    }
    '''

    update_data = {
        "redis_original_id": state.redis_original_id,  # transform_main_from_negative에서 사용
        "final_response": normalized_result,
    }
    return update_data
