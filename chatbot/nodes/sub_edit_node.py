import logging
import re
from typing import List
from langchain_core.runnables import RunnableConfig
from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import ChatPromptTemplate

from chatbot.langchain_service.repos import get_document_as_sentence_list
from chatbot.langchain_service.repos.redis_common_repo import render_html_with_highlights
from chatbot.langchain_service.tools import edit_tool_by_negative_sentence_not_reason
from chatbot.config.model_router import get_chat_model
from chatbot.states.state import EditState

logger = logging.getLogger(__name__)


def _split_to_sentences(doc_list: List[str]) -> List[str]:
    """긴 텍스트 청크를 개별 문장으로 분리."""
    sentences = []
    for chunk in doc_list:
        # 마침표/물음표/느낌표 뒤에서 분리 (단, 약어 등은 고려)
        parts = re.split(r'(?<=[.?!])\s+', chunk.strip())
        for part in parts:
            part = part.strip()
            if part:
                sentences.append(part)
    return sentences


async def edit_dispatcher_node(state: EditState):
    negative_data = state.negative_sentence_list or []
    normalized_negative_data = [item for item in negative_data if isinstance(item, dict)]
    use_internal_llm = state.use_internal_llm or len(normalized_negative_data) == 0

    return {
        "negative_sentence_list": normalized_negative_data,
        "style_profile": state.style_profile or "",
        "use_internal_llm": use_internal_llm,
        "fallback_reason": (
            state.fallback_reason or "negative_sentence_list_missing_or_empty"
        ) if use_internal_llm else "",
    }


async def _fallback_edit_by_internal_llm(
    original_document_list: List[str],
    style_profile: str,
    style_directive: str = "",
) -> List[dict]:
    if not original_document_list:
        return []

    parser = JsonOutputParser()
    fallback_prompt = ChatPromptTemplate.from_messages([
        ("system", """
당신은 문서 톤/문맥을 정리하는 편집자입니다.
문서 전체를 검토해 어색하거나 비즈니스 문맥에 맞지 않는 문장만 골라 수정하세요.
출력은 반드시 JSON 리스트만 반환하세요.

출력 형식:
[
  {"sentence_idx": 0, "edited_sentence": "수정 문장"}
]
"""),
        ("human", """
[원본 문서]
{original_document}

[스타일 가이드]
{style_profile}

[팀장 작성 규칙]
{style_directive}

수정이 필요한 문장만 JSON 리스트로 반환하세요.
"""),
    ])
    chain = fallback_prompt | get_chat_model("edit_fallback") | parser
    response_data = await chain.ainvoke({
        "original_document": original_document_list,
        "style_profile": style_profile or "",
        "style_directive": style_directive or "(없음)",
    })
    return response_data if isinstance(response_data, list) else []


# 1. 노드 함수를 async def로 변경
async def edit_node_by_negative_main_topic(state: EditState, config: RunnableConfig):
    logger.info("edit_서브 그래프의 edit_node_by_negative_main_topic 노드 진입 ")
    redis_client = config["configurable"].get("redis_client")

    logger.debug(f"edit_state의 적용 여부 확인 {state}")
    # 2. Redis 데이터 조회 도구를 비동기(await)로 호출
    original_document_list: List[str] = await get_document_as_sentence_list(
        redis_key = state.redis_original_key,
        redis_client = redis_client
    )
    negative_data = state.negative_sentence_list
    logger.debug(f"edit_node의 negative_data : {negative_data}")

    # 전체 텍스트를 하나로 합쳐서 부정문을 직접 제거 (청크 경계 문제 회피)
    full_text = " ".join(s.strip() for s in original_document_list if s.strip())
    logger.debug(f"edit_node의 full_text (길이={len(full_text)}): {full_text[:200]}...")

    negative_texts = []
    for neg in (negative_data or []):
        neg_sentence = neg.get("sentence", "") if isinstance(neg, dict) else str(neg)
        if neg_sentence.strip():
            negative_texts.append(neg_sentence.strip())

    removed_count = 0
    actually_removed = []
    for neg_text in negative_texts:
        if neg_text in full_text:
            full_text = full_text.replace(neg_text, "")
            removed_count += 1
            actually_removed.append(neg_text)
            logger.debug(f"edit_node: 부정문 제거 → '{neg_text[:60]}'")

    # 연속 공백 정리
    full_text = re.sub(r'\s{2,}', ' ', full_text).strip()
    logger.info(f"edit_node: {removed_count}개 부정문 제거, 결과 텍스트 길이={len(full_text)}")

    # 문장 단위로 분리하여 HTML 변환 (폴백용)
    edited_sentences = _split_to_sentences([full_text])
    edit_document_list = []
    edited_html = "".join(f"<p>{s}</p>" for s in edited_sentences if s.strip())
    logger.info(f"edit_node의 edited_html 생성 완료: 길이={len(edited_html)}")

    update_data = {
        "edit_document_list": edit_document_list,
        "final_edit_response": edited_html,
        "removed_sentences": actually_removed,  # 백엔드에서 Delta 서지컬 삭제용
    }

    return update_data


def _apply_edits_to_document(original_list: List[str], edits: List[dict]) -> List[str]:
    """
    원본 문서 리스트에 수정 사항을 적용하여 수정된 전체 문서를 반환.
    
    Args:
        original_list: 원본 문장 리스트 (인덱스 0부터 시작)
        edits: [{"sentence_idx": int, "editted_sentence": str}, ...] 형태의 수정 목록
    
    Returns:
        수정이 적용된 전체 문장 리스트
    """
    result = original_list.copy()
    for edit_item in edits:
        idx = edit_item.get("sentence_idx")
        new_sentence = edit_item.get("edited_sentence") or edit_item.get("editted_sentence") or ""
        if idx is not None and 0 <= idx < len(result):
            result[idx] = new_sentence
    return result
