"""
부정문 선정 도구.

선행 조건: state.selected_topic_id 가 있어야 함 (사용자가 주제문 5개 중 하나를 선택한 후 진입).
"""
from typing import Annotated
from langchain_core.tools import tool, InjectedToolCallId
from langchain_core.messages import ToolMessage
from langgraph.prebuilt import InjectedState
from langgraph.types import Command

from chatbot.states.state import LangGraphState
from chatbot.workflows.sub_negative_selection_workflow import negative_sub_graph


@tool
async def find_negatives_tool(
    state: Annotated[LangGraphState, InjectedState],
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command:
    """사용자가 주제문을 선택한 직후(state.selected_topic_id 가 채워진 상태)
    부정문(주제와 안 맞는 문장)을 찾아달라고 요청했을 때 호출한다.

    selected_topic_id 가 없으면 거절 응답을 반환한다.
    """
    if not state.selected_topic_id:
        return Command(
            update={
                "messages": [
                    ToolMessage("주제문 미선택", tool_call_id=tool_call_id, name="find_negatives_tool")
                ],
                "response_type": "exception",
                "final_response": "먼저 주제문을 선택해 주세요.",
            },
            goto="unified_response_node",
        )

    sub_input = {
        "redis_original_id": state.redis_original_key or "",
        "main_topic": state.main_topic or "",
        "negative_sentence_list": [],
        "final_response": None,
    }
    sub_result = await negative_sub_graph.ainvoke(sub_input)

    final = sub_result.get("final_response") or {}
    return Command(
        update={
            "messages": [
                ToolMessage("부정문 선정 완료", tool_call_id=tool_call_id, name="find_negatives_tool")
            ],
            "response_type": "selection_negative_sentence",
            "final_response": final,
        },
        goto="unified_response_node",
    )
