import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from chatbot.nodes.unified_response_node import unified_response_node
from chatbot.states.state import LangGraphState


@pytest.mark.asyncio
async def test_uses_existing_response_type_if_set_by_tool():
    state = LangGraphState(
        response_type="apply_document",
        final_response="적용 완료",
        messages=[HumanMessage(content="적용해줘")],
    )
    result = await unified_response_node(state)
    assert result["response_type"] == "apply_document"
    assert result["final_response"] == "적용 완료"


@pytest.mark.asyncio
async def test_falls_back_to_general_chat_when_no_tool_called():
    state = LangGraphState(
        response_type="",
        final_response=None,
        messages=[
            HumanMessage(content="안녕"),
            AIMessage(content="안녕하세요. 무엇을 도와드릴까요?"),
        ],
    )
    result = await unified_response_node(state)
    assert result["response_type"] == "general_chat"
    assert "안녕" in result["final_response"]


@pytest.mark.asyncio
async def test_uses_tool_message_when_dispatcher_returns_empty():
    # dispatcher 가 ToolMessage 받고 후속 응답을 못 만든 케이스 — ToolMessage 텍스트를 그대로 사용
    state = LangGraphState(
        response_type="",
        final_response=None,
        messages=[
            HumanMessage(content="보완할 부분 알려줘"),
            AIMessage(content="", tool_calls=[{"name": "flex_document_tool", "args": {}, "id": "t1"}]),
            ToolMessage(content="문서 보완 제안 텍스트", tool_call_id="t1", name="flex_document_tool"),
            AIMessage(content=""),  # 두 번째 iter 가 빈 응답
        ],
    )
    result = await unified_response_node(state)
    assert result["response_type"] == "flex_document"
    assert result["final_response"] == "문서 보완 제안 텍스트"


@pytest.mark.asyncio
async def test_falls_back_when_no_messages():
    state = LangGraphState(response_type="", final_response=None, messages=[])
    result = await unified_response_node(state)
    assert result["response_type"] == "general_chat"
    assert "응답을 생성하지 못했습니다" in result["final_response"]
