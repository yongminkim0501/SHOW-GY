"""
부정문 편집 도구.

선행 조건: state.selected_negative_id 가 있어야 함 (사용자가 부정문 중 선택한 후 진입).
"""
from typing import Annotated
from langchain_core.tools import tool, InjectedToolCallId
from langchain_core.messages import ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.prebuilt import InjectedState
from langgraph.types import Command

from chatbot.states.state import LangGraphState
from chatbot.workflows.sub_edit_workflow import edit_sub_graph


@tool
async def edit_negatives_tool(
    state: Annotated[LangGraphState, InjectedState],
    tool_call_id: Annotated[str, InjectedToolCallId],
    config: RunnableConfig,
) -> Command:
    """사용자가 부정문을 선택한 직후(state.selected_negative_id 가 채워진 상태)
    선택된 부정문들을 편집/수정해달라고 요청했을 때 호출한다.

    selected_negative_id 가 없으면 거절 응답을 반환한다.
    """
    if not state.selected_negative_id:
        return Command(
            update={
                "messages": [
                    ToolMessage("부정문 미선택", tool_call_id=tool_call_id, name="edit_negatives_tool")
                ],
                "response_type": "exception",
                "final_response": (
                    "편집하려면 먼저 부정문 목록에서 수정할 문장을 선택해야 해요. "
                    "부정문 목록이 아직 없으시면 \"부정문 찾아줘\" 라고 말씀해 주세요. "
                    "주제문도 없으시다면 \"주제문 추출해줘\" 부터 진행하면 됩니다."
                ),
            },
            goto="unified_response_node",
        )

    sub_input = {
        "redis_original_key": state.redis_original_key or "",
        "negative_sentence_list": [],
        "final_edit_response": [],
        "removed_sentences": [],
        "style_profile": state.style_profile or "",
        "style_directive": state.style_directive or "",
        "use_internal_llm": False,
        "fallback_reason": "",
    }
    sub_result = await edit_sub_graph.ainvoke(sub_input, config=config)

    final_edit = sub_result.get("final_edit_response") or []
    removed = sub_result.get("removed_sentences") or []
    return Command(
        update={
            "messages": [
                ToolMessage(
                    f"편집 완료 (수정 {len(final_edit)}건, 삭제 {len(removed)}건)",
                    tool_call_id=tool_call_id,
                    name="edit_negatives_tool",
                )
            ],
            "response_type": "final_edit",
            "final_edit_response": final_edit,
            "removed_sentences": removed,
        },
        goto="unified_response_node",
    )
