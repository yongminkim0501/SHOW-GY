from typing import List
from langchain_core.runnables import RunnableConfig

from chatbot.langchain_service.repos import get_document_as_sentence_list
from chatbot.langchain_service.repos.redis_common_repo import render_html_with_highlights
from chatbot.langchain_service.tools import edit_tool_by_negative_sentence_not_reason, get_original_data
from chatbot.states.state import EditState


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
    print(f"edit_node의 negative_data : {negative_data}")
    edit_document_list: List[dict] = await edit_tool_by_negative_sentence_not_reason(
        original_document_list=original_document_list,
        negative_data=negative_data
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

