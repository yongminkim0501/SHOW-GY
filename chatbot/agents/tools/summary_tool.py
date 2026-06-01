"""문서 요약 도구. 기존 handle_summary 를 호출하는 thin wrapper."""
from typing import Annotated
from langchain_core.tools import tool
from langgraph.prebuilt import InjectedState

from chatbot.states.state import LangGraphState
from chatbot.handlers import simple_handlers


@tool
async def summary_tool(
    state: Annotated[LangGraphState, InjectedState],
) -> str:
    """사용자가 '이 문서 요약해줘' 처럼 명시적으로 요약을 요청했을 때만 호출.

    자유 평가/분석은 flex_document_tool 을 사용한다.
    """
    document = state.document or ""
    query = state.query or "요약해줘"
    result = await simple_handlers.handle_summary(query, document)
    data = (result or {}).get("data") or {}
    return data.get("final_response") or "요약을 생성할 수 없습니다."
