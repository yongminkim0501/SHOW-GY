"""
부정문 선정 도구.

선행 조건: state.selected_topic_id 가 있어야 함 (사용자가 주제문 5개 중 하나를 선택한 후 진입).
"""
from typing import Annotated
from langchain_core.tools import tool, InjectedToolCallId
from langchain_core.messages import ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.prebuilt import InjectedState
from langgraph.types import Command

from chatbot.states.state import LangGraphState
from chatbot.workflows.sub_negative_selection_workflow import negative_sub_graph


@tool
async def find_negatives_tool(
    state: Annotated[LangGraphState, InjectedState],
    tool_call_id: Annotated[str, InjectedToolCallId],
    config: RunnableConfig,
) -> Command:
    """사용자가 주제문을 선택한 직후(state.selected_topic_id 가 채워진 상태)
    부정문(주제와 안 맞는 문장)을 찾아달라고 요청했을 때 호출한다.

    selected_topic_id 가 없으면 거절 응답을 반환한다.
    """
    # main_topic 결정 우선순위:
    #   1. state.main_topic (카드 선택 후 채워진 정식 상태)
    #   2. state.query (현재 턴 입력) — 30자 이상 본문체일 때
    #   3. messages history 안 가장 최근 30자+ HumanMessage — "그거로 찾자" 같이 짧은 명령 직전에
    #      사용자가 본문체로 주제를 직접 적었던 케이스 대응
    effective_topic = (state.main_topic or "").strip()
    if not effective_topic and state.query:
        q = state.query.strip()
        if len(q) >= 30:
            effective_topic = q
    if not effective_topic and state.messages:
        from langchain_core.messages import HumanMessage as _Hm
        # 가장 최근부터 거꾸로
        for m in reversed(state.messages):
            if isinstance(m, _Hm):
                content = m.content if isinstance(m.content, str) else ""
                c = content.strip()
                # 현재 query 와 같으면 패스 (이미 위에서 확인)
                if c and c != (state.query or "").strip() and len(c) >= 30:
                    effective_topic = c
                    break

    if not effective_topic and not state.selected_topic_id:
        return Command(
            update={
                "messages": [
                    ToolMessage("주제문 미선택", tool_call_id=tool_call_id, name="find_negatives_tool")
                ],
                "response_type": "exception",
                "final_response": (
                    "부정문을 찾으려면 먼저 문서의 주제문이 있어야 해요. "
                    "주제문 추출은 검색 API 를 호출해서 30초~1분 정도 걸립니다. "
                    "주제문 추출부터 진행할까요? \"주제문 추출해줘\" 라고 말씀해 주시면 바로 시작합니다."
                ),
            },
            goto="unified_response_node",
        )

    sub_input = {
        "redis_original_id": state.redis_original_key or "",
        "main_topic": effective_topic,
        "negative_sentence_list": [],
        "final_response": None,
    }
    sub_result = await negative_sub_graph.ainvoke(sub_input, config=config)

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
