import pytest
from langgraph.types import Command
from chatbot.agents.tools.reject_out_of_scope_tool import reject_out_of_scope_tool


@pytest.mark.asyncio
async def test_reject_returns_command_with_exception_response_type():
    # @tool 로 감싸진 함수는 .ainvoke 로 호출
    result = await reject_out_of_scope_tool.ainvoke(
        {"reason": "사용자가 날씨를 물었음"}
    )
    assert isinstance(result, Command)
    update = result.update
    assert update["response_type"] == "exception"
    assert "SHOW-GY" in update["final_response"]
