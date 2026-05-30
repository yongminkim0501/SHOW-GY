"""
자유 문서 작업 도구.

요약/재구성/검색/수정/추가/평가/약점/한계/보완 등 정형 워크플로우가 아닌
모든 자유 발화를 처리한다. 기존 handle_flexible_document_task 를 호출하는 thin wrapper.
"""
from typing import Annotated
from langchain_core.tools import tool
from langgraph.prebuilt import InjectedState

from chatbot.states.state import LangGraphState
from chatbot.handlers.simple_handlers import handle_flexible_document_task


@tool
async def flex_document_tool(
    query: str,
    state: Annotated[LangGraphState, InjectedState],
) -> str:
    """문서에 대한 자유 작업: 요약/재구성/평가/약점/강점/장단점/보완점/개선점/한계 분석,
    문서 내부 검색/설명, 문장·문단 수정/보완/추가 초안 작성.

    정형 흐름(주제문 5개 추출, 부정문 선정, 편집)이 아닌 모든 자유 발화에 사용한다.

    Args:
        query: 사용자 요청 (그대로 또는 LLM 이 압축해서 전달).
    """
    document = state.document or ""
    history = state.messages or []
    result = await handle_flexible_document_task(query, document, history=history)
    data = (result or {}).get("data") or {}
    return data.get("final_response") or "요청을 처리할 수 없습니다."
