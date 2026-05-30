"""
주제문 5개 생성 도구.

검색 API(Google CSE / Naver / Jina Reader / Jina Reranker)를 호출하므로 느림(수십 초~분).
사용자가 명시적으로 '주제문 추출', '주제 분석', '주제문 5개 만들어줘' 같이 요청한 경우에만 호출.
"""
from typing import Annotated
from langchain_core.tools import tool, InjectedToolCallId
from langchain_core.messages import ToolMessage
from langgraph.prebuilt import InjectedState
from langgraph.types import Command

from chatbot.states.state import LangGraphState
from chatbot.workflows.sub_main_topic_selection_workflow import sub_selection_topic_graph


@tool
async def generate_topics_tool(
    state: Annotated[LangGraphState, InjectedState],
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command:
    """사용자가 '주제문 추출/생성', '주제 분석', '주제문 5개 만들어' 같이 *명시적으로*
    주제문 추출을 요청한 경우에만 호출한다.

    경고: 외부 검색 API 를 다 도는 비싼 도구. 자유 평가/분석은 flex_document_tool 사용.
    """
    sub_input = {
        "main_topic": [],
        "query": state.query or "",
        "input_docs_check": bool(state.input_docs_check),
        "input_docs": [],
        "has_input_docs": bool(state.input_docs_check),
        "search_query": "",
        "redis_original_id": state.redis_original_key or "",
        "final_response": [],
        "reference_sources": [],
        "style_directive": state.style_directive or "",
    }
    sub_result = await sub_selection_topic_graph.ainvoke(sub_input)

    topics = sub_result.get("final_response") or sub_result.get("main_topic") or []
    references = sub_result.get("reference_sources") or []

    return Command(
        update={
            "messages": [
                ToolMessage(f"주제문 {len(topics)}개 생성", tool_call_id=tool_call_id, name="generate_topics_tool")
            ],
            "response_type": "selection_main_topic",
            "final_response": topics,
            "reference_sources": references,
        },
        goto="unified_response_node",
    )
