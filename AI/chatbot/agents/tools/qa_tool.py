"""문서 기반 질의응답 도구. 기존 handle_qa 를 호출하는 thin wrapper."""
from typing import Annotated
from langchain_core.tools import tool
from langgraph.prebuilt import InjectedState

from chatbot.states.state import LangGraphState
from chatbot.handlers import simple_handlers


@tool
async def qa_tool(
    question: str,
    state: Annotated[LangGraphState, InjectedState],
) -> str:
    """사용자가 '이 문서에서 ~~ 가 뭐야?' 처럼 문서 내용에 대해 묻는 경우 호출.

    Args:
        question: 사용자 질문.
    """
    document = state.document or ""
    result = await simple_handlers.handle_qa(question, document)
    data = (result or {}).get("data") or {}
    return data.get("final_response") or "답변을 생성할 수 없습니다."
