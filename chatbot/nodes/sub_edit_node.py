from typing import List
from langchain_core.runnables import RunnableConfig
from langchain_core.output_parsers import JsonOutputParser
from langchain_core.prompts import ChatPromptTemplate

from chatbot.config.model_router import get_chat_model
from chatbot.langchain_service.repos import get_document_as_sentence_list
from chatbot.langchain_service.repos.redis_common_repo import render_html_with_highlights
from chatbot.langchain_service.tools import edit_tool_by_negative_sentence_not_reason
from chatbot.states.state import EditState


def _normalize_sentence_text(value) -> str:
    if value is None:
        return ""
    return " ".join(str(value).split()).strip()


def _resolve_allowed_edit_indices(
    negative_data: List[dict],
    original_document_list: List[str],
) -> set[int]:
    allowed_indices: set[int] = set()
    for item in negative_data or []:
        if not isinstance(item, dict):
            continue

        raw_id = item.get("id", item.get("sentence_idx"))
        if raw_id not in (None, ""):
            try:
                candidate_index = int(str(raw_id))
                if 0 <= candidate_index < len(original_document_list):
                    allowed_indices.add(candidate_index)
                    continue
            except (TypeError, ValueError):
                pass

        sentence = _normalize_sentence_text(item.get("sentence"))
        if not sentence:
            continue
        for index, original_sentence in enumerate(original_document_list):
            if _normalize_sentence_text(original_sentence) == sentence:
                allowed_indices.add(index)
                break

    return allowed_indices


def _normalize_edit_document_list(
    edit_document_list,
    *,
    original_document_list: List[str],
    allowed_indices: set[int] | None = None,
) -> List[dict]:
    if not isinstance(edit_document_list, list):
        return []

    normalized_edits: List[dict] = []
    seen_indices: set[int] = set()

    for item in edit_document_list:
        if not isinstance(item, dict):
            continue

        raw_index = item.get("sentence_idx", item.get("index"))
        try:
            sentence_idx = int(str(raw_index))
        except (TypeError, ValueError):
            continue

        if sentence_idx < 0 or sentence_idx >= len(original_document_list):
            continue
        if allowed_indices is not None and sentence_idx not in allowed_indices:
            continue
        if sentence_idx in seen_indices:
            continue

        edited_sentence = _normalize_sentence_text(
            item.get("editted_sentence", item.get("edited_sentence"))
        )
        if not edited_sentence:
            continue
        if edited_sentence == _normalize_sentence_text(original_document_list[sentence_idx]):
            continue

        normalized_edits.append(
            {
                "sentence_idx": sentence_idx,
                "editted_sentence": edited_sentence,
            }
        )
        seen_indices.add(sentence_idx)

    return normalized_edits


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
  {"sentence_idx": 0, "editted_sentence": "수정 문장"}
]
"""),
        ("human", """
[원본 문서]
{original_document}

[스타일 가이드]
{style_profile}

수정이 필요한 문장만 JSON 리스트로 반환하세요.
"""),
    ])
    chain = fallback_prompt | get_chat_model("edit_fallback") | parser
    response_data = await chain.ainvoke({
        "original_document": original_document_list,
        "style_profile": style_profile or "",
    })
    return response_data if isinstance(response_data, list) else []


# 1. 노드 함수를 async def로 변경
async def edit_node_by_negative_main_topic(state: EditState, config: RunnableConfig):
    print("edit_서브 그래프의 edit_node_by_negative_main_topic 노드 진입 ")
    redis_client = config["configurable"].get("redis_client")

    print(f"edit_state의 적용 여부 확인 {state}")
    # 2. Redis 데이터 조회 도구를 비동기(await)로 호출
    original_document_list: List[str] = await get_document_as_sentence_list(
        redis_key = state.redis_original_key,
        redis_client = redis_client
    )
    print(f"edit_node의 original_document_list : {original_document_list}")
    negative_data = state.negative_sentence_list
    allowed_indices = (
        _resolve_allowed_edit_indices(negative_data, original_document_list)
        if negative_data
        else None
    )
    print(f"edit_node의 negative_data : {negative_data}")
    if state.use_internal_llm or not negative_data:
        edit_document_list = await _fallback_edit_by_internal_llm(
            original_document_list=original_document_list,
            style_profile=state.style_profile,
        )
    else:
        try:
            edit_document_list = await edit_tool_by_negative_sentence_not_reason(
                original_document_list=original_document_list,
                negative_data=negative_data,
                style_profile=state.style_profile,
            )
        except Exception:
            edit_document_list = await _fallback_edit_by_internal_llm(
                original_document_list=original_document_list,
                style_profile=state.style_profile,
            )
    edit_document_list = _normalize_edit_document_list(
        edit_document_list,
        original_document_list=original_document_list,
        allowed_indices=allowed_indices,
    )
    print(f"edit_node의 edit_document_list: {edit_document_list}")
    
    # 수정된 HTML 렌더링
    edited_html = ""
    try:
        edited_html = await render_html_with_highlights(
            redis_key=state.redis_original_key,
            redis_client=redis_client,
            negative_indices=None,  # 편집 완료 후에는 빨간 밑줄 없음
            edits=edit_document_list  # 수정 사항 적용
        )
        print(f"edit_node의 edited_html 생성 완료: 길이={len(edited_html)}")
    except Exception as e:
        print(f"edit_node의 edited_html 생성 실패: {e}")
        # 실패 시 문장 리스트를 HTML로 간단히 변환
        edited_full_document = _apply_edits_to_document(original_document_list, edit_document_list)
        edited_html = "<br>".join(edited_full_document)
    
    update_data = {
        "edit_document_list": edit_document_list,
        "final_edit_response": edited_html  # 수정된 HTML 반환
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
        new_sentence = edit_item.get("editted_sentence", "")
        if idx is not None and 0 <= idx < len(result):
            result[idx] = new_sentence
    return result
