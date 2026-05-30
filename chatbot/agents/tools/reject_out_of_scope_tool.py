"""
도메인 밖 요청 거절 도구.

dispatcher_agent 가 사용자 발화가 문서 작업과 무관하다고 판단했을 때 호출.
Command(update=...) 로 state.response_type=exception 세팅 + 즉시 unified_response_node 로 점프.

LangGraph 0.4+ : Command.update 안에 매칭되는 ToolMessage 가 반드시 있어야 한다.
"""
from typing import Annotated

from langchain_core.tools import tool, InjectedToolCallId
from langchain_core.messages import ToolMessage
from langgraph.types import Command


SERVICE_REFUSAL_MESSAGE = (
    "죄송합니다. SHOW-GY는 문서 분석/요약/편집 전용 어시스턴트입니다. "
    "해당 요청은 지원하지 않습니다. "
    "다음 기능을 이용해 보세요: 문서 분석, 요약, 부정문 찾기, 문서 편집, 문서 내용 질의응답."
)


@tool
async def reject_out_of_scope_tool(
    reason: str,
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command:
    """문서 작업 도메인 밖 요청(잡담/외부 정보 검색/코딩 도움 등)을 정중히 거절한다.

    Args:
        reason: 왜 도메인 밖이라고 판단했는지의 짧은 사유 (로그/디버그용).
    """
    return Command(
        update={
            "messages": [
                ToolMessage(SERVICE_REFUSAL_MESSAGE, tool_call_id=tool_call_id, name="reject_out_of_scope_tool")
            ],
            "response_type": "exception",
            "final_response": SERVICE_REFUSAL_MESSAGE,
        },
        goto="unified_response_node",
    )
