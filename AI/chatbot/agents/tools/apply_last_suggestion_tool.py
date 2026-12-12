"""
직전 AI 제안을 현재 문서에 직접 반영하는 도구.

response_type=apply_document 를 신호로 던지고 unified_response_node 로 점프.
LangGraph 0.4+ 요구사항: Command.update 안에 매칭 ToolMessage 가 있어야 한다.
"""
import logging
from typing import Annotated

from langchain_core.tools import tool, InjectedToolCallId
from langchain_core.messages import ToolMessage
from langgraph.prebuilt import InjectedState
from langgraph.types import Command

from chatbot.states.state import LangGraphState
from chatbot.handlers import simple_handlers

logger = logging.getLogger(__name__)


@tool
async def apply_last_suggestion_tool(
    query: str,
    state: Annotated[LangGraphState, InjectedState],
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command:
    """직전 대화에서 AI 가 제안한 보완/수정/추가 내용을 현재 문서에 직접 반영한다.

    사용자가 '그대로 적용해줘', '너가 해줘', '반영해줘' 같은 후속 명령을 했을 때 호출.

    Args:
        query: 사용자 후속 요청.
    """
    document = state.document or ""
    backup_for_undo = getattr(state, "document_raw", "") or document
    history = state.messages or []
    result = await simple_handlers.handle_apply_last_suggestion(query, document, history=history)
    data = (result or {}).get("data") or {}
    explain = data.get("final_response") or "직전 제안을 반영했습니다."
    revised = data.get("revised_document") or ""

    logger.warning(
        "[APPLY-TOOL-DEBUG] query=%r doc_len=%s history_len=%s response_type=%s explain_len=%s revised_len=%s revised_preview=%r",
        (query or "")[:80],
        len(document),
        len(history),
        (result or {}).get("response_type"),
        len(explain),
        len(revised),
        revised[:200] if revised else "<EMPTY>",
    )
    return Command(
        update={
            "messages": [
                ToolMessage(explain, tool_call_id=tool_call_id, name="apply_last_suggestion_tool")
            ],
            "response_type": "apply_document",
            "final_response": explain,
            "revised_document": revised,
            # diff_summary_tool 이 "방금 뭐 바꿨어?" 응답하려면 적용 *전* 본문이 필요.
            "previous_document": backup_for_undo,
        },
        goto="unified_response_node",
    )
