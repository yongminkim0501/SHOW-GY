import pytest
from langchain_core.messages import AIMessage, HumanMessage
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
