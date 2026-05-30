"""직전 apply 의 변경 사항을 요약하는 도구.

사용자가 "방금 뭐 바꿨어?", "뭐 바뀐 거야?" 같이 명시 요청하면 호출.
state.previous_document (apply 전) 와 state.document (apply 후 = 현재 frontend 본문) 비교.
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
async def diff_summary_tool(
    state: Annotated[LangGraphState, InjectedState],
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command:
    """사용자가 *직전 적용에서 무엇이 바뀌었는지* 명시적으로 묻는 경우 호출한다.

    호출 트리거 표현 예시:
    - "방금 뭐 바꿨어?", "뭐 바뀐 거야?", "뭐 수정한 거야?"
    - "방금 변경된 내용 알려줘", "지금 어떤 부분 적용됐어?"
    - "diff 보여줘", "변경 사항 요약"

    state.previous_document (apply 전 백업) 와 state.document (현재 frontend 본문) 를 비교한다.
    한 번도 apply 가 일어나지 않았으면 안내 메시지로 빠진다.
    """
    previous = state.previous_document or ""
    current = state.document or ""

    result = await simple_handlers.handle_diff_summary(
        previous_document=previous,
        current_document=current,
    )
    data = (result or {}).get("data") or {}
    text = data.get("final_response") or "변경 사항을 요약하지 못했어요."

    logger.warning(
        "[DIFF-SUMMARY-DEBUG] previous_len=%s current_len=%s text_len=%s",
        len(previous),
        len(current),
        len(text),
    )

    return Command(
        update={
            "messages": [
                ToolMessage(text, tool_call_id=tool_call_id, name="diff_summary_tool")
            ],
            "response_type": "flex_document",
            "final_response": text,
        },
        goto="unified_response_node",
    )
