import pytest
from unittest.mock import patch, AsyncMock
from chatbot.sevice import chatbot_request
from schemas.schema import ChatRequest


@pytest.mark.asyncio
async def test_chatbot_request_routes_through_unified_workflow():
    fake_state = {
        "response_type": "general_chat",
        "final_response": "안녕하세요",
        "messages": [],
    }
    with patch(
        "chatbot.sevice.langgraph_app.ainvoke",
        new=AsyncMock(return_value=fake_state),
    ):
        req = ChatRequest(action="first", query="안녕", thread_id="test-thread")
        resp = await chatbot_request(db=None, redis_client=None, request=req)
    assert resp.status == "success"
    assert resp.response_type == "general_chat"
