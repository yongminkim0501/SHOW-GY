import pytest
from unittest.mock import patch, AsyncMock
from langchain_core.messages import HumanMessage
from chatbot.states.state import LangGraphState
from chatbot.agents.tools.flex_document_tool import flex_document_tool
from chatbot.agents.tools.apply_last_suggestion_tool import apply_last_suggestion_tool
from chatbot.agents.tools.qa_tool import qa_tool
from chatbot.agents.tools.summary_tool import summary_tool


def _make_state(query="테스트", document="문서" * 100, messages=None):
    return LangGraphState(
        query=query,
        document=document,
        messages=messages or [HumanMessage(content=query)],
    )


@pytest.mark.asyncio
async def test_flex_document_tool_calls_handler():
    state = _make_state()
    fake_response = {"data": {"final_response": "보완 제안 텍스트"}}
    with patch(
        "chatbot.agents.tools.flex_document_tool.handle_flexible_document_task",
        new=AsyncMock(return_value=fake_response),
    ):
        result = await flex_document_tool.ainvoke({
            "query": "보완할 부분 알려줘",
            "state": state,
        })
    assert "보완 제안 텍스트" in result


@pytest.mark.asyncio
async def test_apply_last_suggestion_tool_returns_command():
    from langgraph.types import Command
    state = _make_state()
    fake_response = {
        "data": {
            "final_response": "단점 섹션 추가했어요",
            "revised_document": "보완된 본문...",
        }
    }
    with patch(
        "chatbot.agents.tools.apply_last_suggestion_tool.handle_apply_last_suggestion",
        new=AsyncMock(return_value=fake_response),
    ):
        result = await apply_last_suggestion_tool.ainvoke({
            "query": "그대로 적용해줘",
            "state": state,
        })
    assert isinstance(result, Command)
    assert result.update["response_type"] == "apply_document"
    assert result.update["final_response"] == "단점 섹션 추가했어요"
    assert result.update["revised_document"] == "보완된 본문..."


@pytest.mark.asyncio
async def test_qa_tool_returns_text():
    state = _make_state()
    fake_response = {"data": {"final_response": "답변 텍스트"}}
    with patch(
        "chatbot.agents.tools.qa_tool.handle_qa",
        new=AsyncMock(return_value=fake_response),
    ):
        result = await qa_tool.ainvoke({
            "question": "이 문서의 정확도는?",
            "state": state,
        })
    assert "답변 텍스트" in result


@pytest.mark.asyncio
async def test_summary_tool_returns_text():
    state = _make_state()
    fake_response = {"data": {"final_response": "요약본"}}
    with patch(
        "chatbot.agents.tools.summary_tool.handle_summary",
        new=AsyncMock(return_value=fake_response),
    ):
        result = await summary_tool.ainvoke({"state": state})
    assert "요약본" in result
