import pytest
from unittest.mock import patch, AsyncMock
from langgraph.types import Command
from langchain_core.messages import HumanMessage
from chatbot.states.state import LangGraphState
from chatbot.agents.tools.generate_topics_tool import generate_topics_tool
from chatbot.agents.tools.find_negatives_tool import find_negatives_tool
from chatbot.agents.tools.edit_negatives_tool import edit_negatives_tool


def _state(**kwargs):
    base = dict(
        query="테스트",
        document="문서 본문..." * 50,
        messages=[HumanMessage(content="test")],
    )
    base.update(kwargs)
    return LangGraphState(**base)


@pytest.mark.asyncio
async def test_generate_topics_tool_returns_command_with_topics():
    fake_sub_result = {
        "final_response": [{"key_id": "1", "main_topic_sentence": "주제1"}],
        "reference_sources": [{"provider": "google", "url": "https://x"}],
    }
    state = _state()
    with patch(
        "chatbot.workflows.sub_main_topic_selection_workflow.sub_selection_topic_graph.ainvoke",
        new=AsyncMock(return_value=fake_sub_result),
    ):
        result = await generate_topics_tool.ainvoke({"state": state})
    assert isinstance(result, Command)
    assert result.update["response_type"] == "selection_main_topic"
    assert result.update["final_response"][0]["key_id"] == "1"


@pytest.mark.asyncio
async def test_find_negatives_tool_requires_selected_topic_id():
    state = _state(selected_topic_id="")
    result = await find_negatives_tool.ainvoke({"state": state})
    assert isinstance(result, Command)
    assert result.update["response_type"] == "exception"


@pytest.mark.asyncio
async def test_edit_negatives_tool_requires_selected_negative_id():
    state = _state(selected_negative_id="")
    result = await edit_negatives_tool.ainvoke({"state": state})
    assert isinstance(result, Command)
    assert result.update["response_type"] == "exception"
