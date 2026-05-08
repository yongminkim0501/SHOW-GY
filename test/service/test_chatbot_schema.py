"""
ChatbotCallRequest 스키마 validator 테스트.
- 기존 action들 (first, selection_main_topic, ...) 필수 필드 검증
- 신규 action들 (summary, qa, general_chat) query 필수 검증
- 잘못된 action enum 거절
"""
import pytest
from pydantic import ValidationError

from schemas.chatbot_schema import ChatbotCallRequest


def test_first_requires_query():
    with pytest.raises(ValidationError, match="query는 필수"):
        ChatbotCallRequest(action="first")


def test_first_with_query_ok():
    req = ChatbotCallRequest(action="first", query="분석해줘")
    assert req.action == "first"


def test_selection_main_topic_requires_topic_id():
    with pytest.raises(ValidationError, match="topic_id는 필수"):
        ChatbotCallRequest(action="selection_main_topic", query="x")


def test_selection_negative_topic_requires_negative_id():
    with pytest.raises(ValidationError, match="negative_id는 필수"):
        ChatbotCallRequest(action="selection_negative_topic", topic_id="t")


def test_summary_requires_query():
    with pytest.raises(ValidationError, match="query는 필수"):
        ChatbotCallRequest(action="summary")


def test_summary_with_query_ok():
    req = ChatbotCallRequest(action="summary", query="요약해줘")
    assert req.action == "summary"


def test_qa_requires_query():
    with pytest.raises(ValidationError, match="query는 필수"):
        ChatbotCallRequest(action="qa")


def test_qa_with_query_ok():
    req = ChatbotCallRequest(action="qa", query="예상 비용이 얼마야?")
    assert req.action == "qa"


def test_general_chat_requires_query():
    with pytest.raises(ValidationError, match="query는 필수"):
        ChatbotCallRequest(action="general_chat")


def test_general_chat_with_query_ok():
    req = ChatbotCallRequest(action="general_chat", query="안녕!")
    assert req.action == "general_chat"


def test_invalid_action_rejected():
    with pytest.raises(ValidationError):
        ChatbotCallRequest(action="unknown_action", query="x")


def test_to_payload_excludes_none():
    req = ChatbotCallRequest(action="qa", query="hi", topic_id=None)
    payload = req.to_payload()
    assert "topic_id" not in payload
    assert payload["action"] == "qa"
    assert payload["query"] == "hi"
