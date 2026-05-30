"""팀장 스타일 적용 도구. 기존 handle_apply_leader_style 호출."""
from typing import Annotated
from langchain_core.tools import tool
from langgraph.prebuilt import InjectedState
from langgraph.types import Command

from chatbot.states.state import LangGraphState
from chatbot.handlers.simple_handlers import handle_apply_leader_style


@tool
async def apply_leader_style_tool(
    state: Annotated[LangGraphState, InjectedState],
) -> Command:
    """사용자가 '팀장 스타일로 다듬어줘', '팀장님 톤으로' 같이 팀장 스타일 적용을
    명시적으로 요청한 경우 호출.
    """
    query = state.query or ""
    document = state.document or ""
    style_profile = state.style_profile or ""
    result = await handle_apply_leader_style(
        query=query,
        document_text=document,
        style_profile=style_profile,
    )
    data = (result or {}).get("data") or {}
    return Command(
        update={
            "response_type": "apply_leader_style",
            "final_response": data.get("final_response") or {},
        },
        goto="unified_response_node",
    )
