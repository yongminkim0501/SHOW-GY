"""summarize_service 의 순수 헬퍼 단위 테스트 (Anthropic 호출은 mock 부담 큰 데 비해 가치 적음).

테스트 대상:
  - _truncate: 길이 제한
  - _build_user_message: 다중 문서 + query 조립
  - _extract_json_object: 코드펜스/잡설 방어 파싱
"""
import json

import pytest

from service.document.client.claude_summarizer import (
    _build_user_message,
    _extract_json_object,
    _truncate,
)


# ---------------------------------------------------------------------------
# _truncate
# ---------------------------------------------------------------------------
def test_truncate_short_text_returns_as_is():
    assert _truncate("짧은 글", limit=100) == "짧은 글"


def test_truncate_exact_limit_returns_as_is():
    text = "a" * 50
    assert _truncate(text, limit=50) == text


def test_truncate_long_text_keeps_head_and_tail():
    text = "H" * 100 + "M" * 800 + "T" * 100
    result = _truncate(text, limit=200)
    # 결과 길이는 원본보다 짧고, 중간 생략 표시 포함
    assert len(result) < len(text)
    assert "중간 생략" in result
    # 앞부분 일부와 뒷부분 일부가 보존되어야 함
    assert "H" in result
    assert "T" in result


# ---------------------------------------------------------------------------
# _build_user_message
# ---------------------------------------------------------------------------
def test_build_user_message_includes_query_and_all_files():
    msg = _build_user_message(
        documents=[
            {"filename": "보고서A.pdf", "text": "A의 본문"},
            {"filename": "보고서B.pdf", "text": "B의 본문"},
        ],
        query="예산 관점에서 비교",
    )
    assert "예산 관점에서 비교" in msg
    assert "보고서A.pdf" in msg
    assert "보고서B.pdf" in msg
    assert "A의 본문" in msg
    assert "B의 본문" in msg
    assert "[첨부된 문서 수] 2" in msg


def test_build_user_message_empty_query_uses_default():
    msg = _build_user_message(
        documents=[{"filename": "a.pdf", "text": "본문"}],
        query="",
    )
    # query 가 비면 기본 안내문이 들어가야 함
    assert "종합 요약" in msg or "요약" in msg


def test_build_user_message_whitespace_query_uses_default():
    msg = _build_user_message(
        documents=[{"filename": "a.pdf", "text": "본문"}],
        query="   \n  ",
    )
    assert "본문" in msg
    # 사용자 질의 섹션이 빈 문자열로 끝나지 않도록
    assert "[사용자 질의]\n\n" not in msg


def test_build_user_message_missing_text_handled():
    msg = _build_user_message(
        documents=[{"filename": "broken.pdf", "text": ""}],
        query="요약해줘",
    )
    assert "broken.pdf" in msg
    # 빈 본문은 명시적 안내문으로 대체
    assert "본문 추출 실패" in msg or "내용 없음" in msg


def test_build_user_message_missing_filename_uses_fallback():
    msg = _build_user_message(
        documents=[{"text": "본문만 있고 이름 없음"}],
        query="요약",
    )
    # 파일명이 없으면 document_1 같은 기본명 사용
    assert "document_1" in msg
    assert "본문만 있고 이름 없음" in msg


# ---------------------------------------------------------------------------
# _extract_json_object
# ---------------------------------------------------------------------------
def test_extract_json_plain():
    raw = '{"title": "t", "blocks": []}'
    assert _extract_json_object(raw) == {"title": "t", "blocks": []}


def test_extract_json_with_code_fence_with_lang():
    raw = '```json\n{"title": "t", "blocks": []}\n```'
    assert _extract_json_object(raw) == {"title": "t", "blocks": []}


def test_extract_json_with_code_fence_no_lang():
    raw = '```\n{"title": "t", "blocks": []}\n```'
    assert _extract_json_object(raw) == {"title": "t", "blocks": []}


def test_extract_json_with_surrounding_text():
    """Claude 가 'Here is the JSON:' 같은 잡설을 붙여도 파싱 성공해야 함."""
    raw = 'Here is the result:\n{"title": "t", "blocks": [{"type":"paragraph","text":"x"}]}\nThanks!'
    parsed = _extract_json_object(raw)
    assert parsed["title"] == "t"
    assert len(parsed["blocks"]) == 1


def test_extract_json_invalid_raises():
    with pytest.raises((json.JSONDecodeError, ValueError)):
        _extract_json_object("이건 JSON 이 아님")


def test_extract_json_empty_raises():
    with pytest.raises((json.JSONDecodeError, ValueError)):
        _extract_json_object("")


def test_extract_json_only_brace_text_raises():
    """중괄호가 있지만 그 안이 valid JSON 이 아니면 에러."""
    with pytest.raises((json.JSONDecodeError, ValueError)):
        _extract_json_object("{ this is not json }")


def test_extract_json_nested_handles_inner_braces():
    raw = '{"title": "t", "blocks": [{"type":"paragraph","text":"중첩{}된 중괄호"}]}'
    parsed = _extract_json_object(raw)
    assert parsed["blocks"][0]["text"] == "중첩{}된 중괄호"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
