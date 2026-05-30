import pytest
from unittest.mock import patch, AsyncMock, MagicMock
from langchain_core.messages import HumanMessage, AIMessage
from chatbot.states.state import LangGraphState


@pytest.mark.asyncio
async def test_dispatcher_agent_returns_messages_and_increments_iter():
    from chatbot.agents.dispatcher_agent import dispatcher_agent
    state = LangGraphState(
        query="이 문서 보완할 부분 알려줘",
        document="문서..." * 100,
        messages=[HumanMessage(content="이 문서 보완할 부분 알려줘")],
        dispatcher_iterations=0,
    )
    fake_ai_msg = AIMessage(content="응답", tool_calls=[])
    mock_llm = MagicMock()
    mock_llm.ainvoke = AsyncMock(return_value=fake_ai_msg)
    mock_llm.bind_tools = MagicMock(return_value=mock_llm)
    with patch(
        "chatbot.agents.dispatcher_agent.get_chat_model",
        return_value=mock_llm,
    ):
        result = await dispatcher_agent(state)
    assert "messages" in result
    assert result["messages"][0] is fake_ai_msg
    assert result["dispatcher_iterations"] == 1


@pytest.mark.asyncio
async def test_filter_strips_historical_tool_calls_and_tool_messages():
    from chatbot.agents.dispatcher_agent import _filter_for_dispatcher
    from langchain_core.messages import ToolMessage
    prior_human = HumanMessage(content="이전 질문")
    prior_ai_with_calls = AIMessage(
        content="",
        tool_calls=[{"name": "qa_tool", "args": {"question": "x"}, "id": "tc1"}],
    )
    prior_tool = ToolMessage(content="이전 도구 결과", tool_call_id="tc1")
    current_human = HumanMessage(content="새 질문")
    out = _filter_for_dispatcher(
        [prior_human, prior_ai_with_calls, prior_tool, current_human]
    )
    # 결과에 historical ToolMessage 와 tool_calls AIMessage 가 없어야 함
    assert prior_tool not in out
    assert prior_ai_with_calls not in out
    # current_human 은 보존
    assert current_human in out
    # prior_human 은 일반 메시지라 보존
    assert prior_human in out
