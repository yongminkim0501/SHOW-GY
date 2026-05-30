"""
직전 AI 제안을 현재 문서에 직접 반영하는 도구.

response_type=apply_document 를 신호로 던지고 unified_response_node 로 점프.
"""
from typing import Annotated
from langchain_core.tools import tool
from langgraph.prebuilt import InjectedState
from langgraph.types import Command

from chatbot.states.state import LangGraphState
from chatbot.handlers.simple_handlers import handle_apply_last_suggestion


@tool
async def apply_last_suggestion_tool(
    query: str,
    state: Annotated[LangGraphState, InjectedState],
) -> Command:
    """직전 대화에서 AI 가 제안한 보완/수정/추가 내용을 현재 문서에 직접 반영한다.

    사용자가 '그대로 적용해줘', '너가 해줘', '반영해줘' 같은 후속 명령을 했을 때 호출.

    Args:
        query: 사용자 후속 요청.
    """
    document = state.document or ""
    history = state.messages or []
    result = await handle_apply_last_suggestion(query, document, history=history)
    data = (result or {}).get("data") or {}
    return Command(
        update={
            "response_type": "apply_document",
            "final_response": data.get("final_response") or "직전 제안을 반영했습니다.",
            "revised_document": data.get("revised_document") or "",
        },
        goto="unified_response_node",
    )
