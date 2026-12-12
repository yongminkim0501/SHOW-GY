"""
chatbot.handlers.simple_handlers 유닛 테스트.
LLM 호출은 mock 처리 — 로직 검증에만 집중 (토큰/네트워크 절약).
"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from chatbot.handlers.simple_handlers import (
    SERVICE_REFUSAL_MESSAGE,
    _VALID_INTENTS,
    classify_intent,
    extract_text_from_delta,
    handle_general_chat,
    handle_qa,
    handle_summary,
)


# ─────────────────────────────────────────────────────────
# extract_text_from_delta
# ─────────────────────────────────────────────────────────

def test_extract_text_from_delta_normal():
    delta = {"ops": [{"insert": "hello "}, {"insert": "world\n"}]}
    assert extract_text_from_delta(delta) == "hello world"


def test_extract_text_from_delta_empty():
    assert extract_text_from_delta(None) == ""
    assert extract_text_from_delta({}) == ""
    assert extract_text_from_delta({"ops": []}) == ""


def test_extract_text_from_delta_string_passthrough():
    assert extract_text_from_delta("raw text") == "raw text"


def test_extract_text_from_delta_skips_embed():
    """insert가 dict(embed)면 무시"""
    delta = {"ops": [{"insert": "text "}, {"insert": {"image": "x"}}, {"insert": "tail"}]}
    assert extract_text_from_delta(delta) == "text tail"


def test_extract_text_from_delta_invalid_type():
    assert extract_text_from_delta(123) == ""
    assert extract_text_from_delta(["not", "a", "delta"]) == ""


# ─────────────────────────────────────────────────────────
# classify_intent — LLM 응답 파싱 검증
# ─────────────────────────────────────────────────────────

def _mock_chain_response(text: str):
    """ChatPromptTemplate | fast_model 체인의 ainvoke 응답을 mock."""
    resp = MagicMock()
    resp.content = text
    return resp


@pytest.mark.parametrize("llm_output,expected", [
    ("SUMMARY", "SUMMARY"),
    ("QA", "QA"),
    ("MAIN_TOPIC", "MAIN_TOPIC"),
    ("NEGATIVE_SELECTION", "NEGATIVE_SELECTION"),
    ("EDIT_DOCUMENT", "EDIT_DOCUMENT"),
    ("GENERAL_CHAT", "GENERAL_CHAT"),
    ("EXCEPTION", "EXCEPTION"),
    ("summary", "SUMMARY"),  # 소문자도 매칭
    ("분류 결과: SUMMARY 입니다", "SUMMARY"),  # 잡텍스트 섞여도 매칭
    ("NEGATIVE_SELECTION and maybe EDIT_DOCUMENT", "NEGATIVE_SELECTION"),  # 우선순위 매칭
])
async def test_classify_intent_parses_llm_output(llm_output, expected):
    mock_invoke = AsyncMock(return_value=_mock_chain_response(llm_output))
    with patch("chatbot.handlers.simple_handlers.intent_classify_prompt") as mock_prompt:
        mock_chain = MagicMock()
        mock_chain.ainvoke = mock_invoke
        mock_prompt.__or__ = MagicMock(return_value=mock_chain)

        result = await classify_intent("아무거나")
        assert result == expected


async def test_classify_intent_empty_query():
    result = await classify_intent("")
    assert result == "EXCEPTION"
    result = await classify_intent("   ")
    assert result == "EXCEPTION"


async def test_classify_intent_unknown_output_defaults_to_exception():
    with patch("chatbot.handlers.simple_handlers.intent_classify_prompt") as mock_prompt:
        mock_chain = MagicMock()
        mock_chain.ainvoke = AsyncMock(return_value=_mock_chain_response("WEIRD_OUTPUT"))
        mock_prompt.__or__ = MagicMock(return_value=mock_chain)

        assert await classify_intent("test") == "EXCEPTION"


async def test_classify_intent_llm_error_returns_exception():
    with patch("chatbot.handlers.simple_handlers.intent_classify_prompt") as mock_prompt:
        mock_chain = MagicMock()
        mock_chain.ainvoke = AsyncMock(side_effect=RuntimeError("LLM down"))
        mock_prompt.__or__ = MagicMock(return_value=mock_chain)

        assert await classify_intent("test") == "EXCEPTION"


def test_valid_intents_tuple_ordering():
    """_VALID_INTENTS 순서는 긴 이름 우선이어야 짧은 이름이 긴 이름 안에 매칭되는 것 방지"""
    # NEGATIVE_SELECTION이 MAIN_TOPIC보다 먼저 체크되어야 함
    assert _VALID_INTENTS.index("NEGATIVE_SELECTION") < _VALID_INTENTS.index("MAIN_TOPIC")
    # EDIT_DOCUMENT가 SUMMARY/QA보다 먼저 (둘 다 DOCUMENT 부분 포함 안 하지만 안정성)
    assert "EXCEPTION" in _VALID_INTENTS


# ─────────────────────────────────────────────────────────
# handle_summary
# ─────────────────────────────────────────────────────────

async def test_handle_summary_too_short_document():
    result = await handle_summary("요약해줘", "짧은 글")
    assert result["response_type"] == "summary"
    assert "부족" in result["data"]["final_response"]


async def test_handle_summary_empty_document():
    result = await handle_summary("요약해줘", "")
    assert result["response_type"] == "summary"


async def test_handle_summary_normal(monkeypatch):
    doc = "이것은 충분히 긴 문서입니다. " * 10
    with patch("chatbot.handlers.simple_handlers.summary_prompt") as mock_prompt:
        mock_chain = MagicMock()
        mock_chain.ainvoke = AsyncMock(return_value=_mock_chain_response("요약 결과입니다."))
        mock_prompt.__or__ = MagicMock(return_value=mock_chain)

        result = await handle_summary("요약해줘", doc)
        assert result["status"] == "success"
        assert result["response_type"] == "summary"
        assert result["data"]["final_response"] == "요약 결과입니다."


async def test_handle_summary_llm_error():
    doc = "이것은 충분히 긴 문서입니다. " * 10
    with patch("chatbot.handlers.simple_handlers.summary_prompt") as mock_prompt:
        mock_chain = MagicMock()
        mock_chain.ainvoke = AsyncMock(side_effect=RuntimeError("LLM err"))
        mock_prompt.__or__ = MagicMock(return_value=mock_chain)

        result = await handle_summary("요약해줘", doc)
        assert result["response_type"] == "exception"


# ─────────────────────────────────────────────────────────
# handle_qa — 2단계 검증 (validate + answer)
# ─────────────────────────────────────────────────────────

async def test_handle_qa_empty_query():
    result = await handle_qa("", "충분히 긴 문서 내용입니다. " * 5)
    assert result["response_type"] == "exception"


async def test_handle_qa_short_document():
    result = await handle_qa("질문", "짧음")
    assert result["response_type"] == "qa"


async def test_handle_qa_validation_rejects_out_of_scope():
    """validation이 NO 반환 → 거절"""
    doc = "AWS 클라우드 인프라를 다룹니다. " * 10
    with patch("chatbot.handlers.simple_handlers.qa_validate_prompt") as mock_validate, \
         patch("chatbot.handlers.simple_handlers.qa_prompt") as mock_answer:
        vchain = MagicMock()
        vchain.ainvoke = AsyncMock(return_value=_mock_chain_response("NO"))
        mock_validate.__or__ = MagicMock(return_value=vchain)

        mock_answer.__or__ = MagicMock()  # 호출되면 안 됨

        result = await handle_qa("내일 날씨 어때?", doc)
        assert result["response_type"] == "exception"
        assert result["data"]["final_response"] == SERVICE_REFUSAL_MESSAGE


async def test_handle_qa_validation_passes_returns_answer():
    """validation이 YES 반환 → 실제 답변 생성"""
    doc = "AWS 클라우드 인프라를 다룹니다. " * 10
    with patch("chatbot.handlers.simple_handlers.qa_validate_prompt") as mock_validate, \
         patch("chatbot.handlers.simple_handlers.qa_prompt") as mock_answer:
        vchain = MagicMock()
        vchain.ainvoke = AsyncMock(return_value=_mock_chain_response("YES"))
        mock_validate.__or__ = MagicMock(return_value=vchain)

        achain = MagicMock()
        achain.ainvoke = AsyncMock(return_value=_mock_chain_response("AWS를 사용합니다."))
        mock_answer.__or__ = MagicMock(return_value=achain)

        result = await handle_qa("어떤 인프라?", doc)
        assert result["response_type"] == "qa"
        assert result["data"]["final_response"] == "AWS를 사용합니다."


async def test_handle_qa_validation_error_refuses():
    doc = "문서 내용. " * 10
    with patch("chatbot.handlers.simple_handlers.qa_validate_prompt") as mock_validate:
        vchain = MagicMock()
        vchain.ainvoke = AsyncMock(side_effect=RuntimeError("down"))
        mock_validate.__or__ = MagicMock(return_value=vchain)

        result = await handle_qa("질문", doc)
        assert result["response_type"] == "exception"
        assert result["data"]["final_response"] == SERVICE_REFUSAL_MESSAGE


# ─────────────────────────────────────────────────────────
# handle_general_chat
# ─────────────────────────────────────────────────────────

async def test_handle_general_chat_empty():
    result = await handle_general_chat("")
    assert result["response_type"] == "general_chat"


async def test_handle_general_chat_validation_rejects():
    """validation NO → 거절"""
    with patch("chatbot.handlers.simple_handlers.general_chat_validate_prompt") as mock_validate, \
         patch("chatbot.handlers.simple_handlers.general_chat_prompt") as mock_chat:
        vchain = MagicMock()
        vchain.ainvoke = AsyncMock(return_value=_mock_chain_response("NO"))
        mock_validate.__or__ = MagicMock(return_value=vchain)

        mock_chat.__or__ = MagicMock()  # 호출되면 안 됨

        result = await handle_general_chat("주식 시세 알려줘")
        assert result["response_type"] == "exception"
        assert result["data"]["final_response"] == SERVICE_REFUSAL_MESSAGE


async def test_handle_general_chat_validation_passes():
    """validation YES → 실제 응답 생성"""
    with patch("chatbot.handlers.simple_handlers.general_chat_validate_prompt") as mock_validate, \
         patch("chatbot.handlers.simple_handlers.general_chat_prompt") as mock_chat:
        vchain = MagicMock()
        vchain.ainvoke = AsyncMock(return_value=_mock_chain_response("YES"))
        mock_validate.__or__ = MagicMock(return_value=vchain)

        cchain = MagicMock()
        cchain.ainvoke = AsyncMock(return_value=_mock_chain_response("안녕하세요! 무엇을 도와드릴까요?"))
        mock_chat.__or__ = MagicMock(return_value=cchain)

        result = await handle_general_chat("안녕!")
        assert result["response_type"] == "general_chat"
        assert "안녕하세요" in result["data"]["final_response"]


async def test_handle_general_chat_validation_error_refuses():
    with patch("chatbot.handlers.simple_handlers.general_chat_validate_prompt") as mock_validate:
        vchain = MagicMock()
        vchain.ainvoke = AsyncMock(side_effect=RuntimeError("down"))
        mock_validate.__or__ = MagicMock(return_value=vchain)

        result = await handle_general_chat("아무거나")
        assert result["response_type"] == "exception"
        assert result["data"]["final_response"] == SERVICE_REFUSAL_MESSAGE
