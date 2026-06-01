"""문서 마크다운 양식 복원 도구.

본문 텍스트 자체는 한 글자도 바꾸지 않고, 헤딩/리스트/표 같은 마크다운 구조 표기만 복원한다.
apply_last_suggestion 적용 직후 마크다운이 평문화되거나, 외부에서 평문 본문이 붙여진
경우 사용자가 "양식 풀렸다 / 마크다운 다시 잡아줘 / 형식 깨졌어 / 헤딩 살려줘" 같이
명시 요청하면 dispatcher 가 이 도구를 호출한다.

dispatcher 가 apply_leader_style_tool 을 잘못 고르는 경우를 막기 위한 전용 분기.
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
async def restore_markdown_format_tool(
    state: Annotated[LangGraphState, InjectedState],
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command:
    """사용자가 *현재 문서 양식(마크다운 헤딩/리스트)이 풀려서 복원해달라*고 명시 요청한 경우 호출한다.

    호출 트리거 표현 예시:
    - "문서 양식 풀렸어 다시 적용해줘"
    - "마크다운 깨졌어 / 마크다운 다시 잡아줘"
    - "헤딩 살려줘 / 제목 형식 복원해줘"
    - "형식이 평문이 됐어 구조 다시 만들어줘"

    팀장 스타일/규칙 적용(`apply_leader_style_tool`)이 아니라 *순수 구조 복원* 만 수행한다.
    본문 텍스트는 한 글자도 바꾸지 않고 `#`, `##`, `- ` 같은 마크다운 마커만 추가한다.
    """
    document = state.document or ""

    result = await simple_handlers.handle_restore_markdown_format(document)
    data = (result or {}).get("data") or {}
    response_type = (result or {}).get("response_type") or "apply_document"
    explain = data.get("final_response") or "본문 마크다운 구조를 복원했어요."
    revised = data.get("revised_document") or ""

    logger.warning(
        "[RESTORE-MD-DEBUG] doc_len=%s response_type=%s revised_len=%s revised_preview=%r",
        len(document),
        response_type,
        len(revised),
        revised[:200] if revised else "<EMPTY>",
    )

    return Command(
        update={
            "messages": [
                ToolMessage(explain, tool_call_id=tool_call_id, name="restore_markdown_format_tool")
            ],
            "response_type": response_type,
            "final_response": explain,
            "revised_document": revised,
            "previous_document": document,
        },
        goto="unified_response_node",
    )
