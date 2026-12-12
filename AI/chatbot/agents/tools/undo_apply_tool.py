"""
직전 apply 작업을 되돌리는 도구.

사용자가 "이전 상태로 돌려줘", "되돌려", "원상복구", "취소", "방금 한 거 취소" 같이
*직전에 본문에 적용한 변경을 되돌려 달라고 명시* 한 경우 호출.

state.previous_document 가 apply 직전 본문 백업 (apply_input_docs_tool / apply_last_suggestion_tool /
apply_leader_style_tool 등이 적용 직전에 저장). 그것을 다시 revised_document 로 복원.

1단계 undo 만 지원 — 직전 apply 1회만 되돌릴 수 있고, 그 이후엔 백업 없음.
"""
import logging
from typing import Annotated

from langchain_core.tools import tool, InjectedToolCallId
from langchain_core.messages import ToolMessage
from langgraph.prebuilt import InjectedState
from langgraph.types import Command

from chatbot.states.state import LangGraphState

logger = logging.getLogger(__name__)


@tool
async def undo_apply_tool(
    state: Annotated[LangGraphState, InjectedState],
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command:
    """직전 본문 적용 (apply_input_docs/apply_last_suggestion/apply_leader_style) 을 1회 되돌린다.

    사용자가 "이전 상태로", "되돌려", "원래대로", "취소", "방금 한 거 취소" 등을 요청한 경우 호출.
    """
    previous = (state.previous_document or "").strip()
    # 현재 본문은 raw HTML 우선 (양식 보존). state.document 는 plaintext 라 redo 시 양식 손실.
    current = getattr(state, "document_raw", "") or (state.document or "")

    if not previous:
        explain = (
            "되돌릴 수 있는 이전 본문이 없습니다. "
            "방금 본문을 변경하신 적이 없거나, 이미 한 번 되돌리신 상태입니다."
        )
        return Command(
            update={
                "messages": [ToolMessage(explain, tool_call_id=tool_call_id, name="undo_apply_tool")],
                "response_type": "apply_document",
                "final_response": explain,
                "revised_document": "",
                "previous_document": current,  # 백업 슬롯 비움
            },
            goto="unified_response_node",
        )

    logger.warning(
        "[UNDO-APPLY] restoring previous (prev_len=%s current_len=%s)",
        len(previous), len(current),
    )
    explain = "직전 변경 사항을 되돌렸습니다. 본문이 변경 이전 상태로 복원되었어요."

    return Command(
        update={
            "messages": [ToolMessage(explain, tool_call_id=tool_call_id, name="undo_apply_tool")],
            "response_type": "apply_document",
            "final_response": explain,
            "revised_document": previous,
            # 다시 한 번 undo 하면 *현재* 본문이 이전이 되도록 슬롯 갱신 (redo 흐름)
            "previous_document": current,
        },
        goto="unified_response_node",
    )
