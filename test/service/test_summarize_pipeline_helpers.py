"""summarize_pipeline 의 순수/세미-순수 헬퍼 단위 테스트.

전체 파이프라인(run_summarize_pipeline)은 DB + Anthropic + 파일 IO 가 얽혀 있어
통합 테스트 영역이라 여기선 다루지 않음. 추출/조립 헬퍼만 검증.
"""
from pathlib import Path

import pytest

from service.document.pipeline.summarize_pipeline import (
    _PER_DOC_TEXT_LIMIT,
    _extract_text,
    _extract_text_from_plain,
    _truncate,
    build_documents_payload,
)


def test_truncate_short_text_returns_as_is():
    assert _truncate("hello", limit=10) == "hello"


def test_truncate_long_text_cut_to_limit():
    text = "a" * 1000
    assert _truncate(text, limit=100) == "a" * 100


def test_extract_text_from_plain_reads_utf8(tmp_path: Path):
    f = tmp_path / "sample.txt"
    f.write_text("안녕\n세상", encoding="utf-8")
    result = _extract_text_from_plain(str(f))
    assert "안녕" in result
    assert "세상" in result


def test_extract_text_from_plain_missing_file_returns_empty():
    result = _extract_text_from_plain("/no/such/file.txt")
    assert result == ""


def test_extract_text_dispatches_by_extension(tmp_path: Path):
    f = tmp_path / "x.md"
    f.write_text("# heading", encoding="utf-8")
    # md 도 plain 으로 처리됨
    assert _extract_text(str(f), ".md") == "# heading"
    assert _extract_text(str(f), ".txt") == "# heading"
    # 미지원 확장자는 빈 문자열
    assert _extract_text(str(f), ".docx") == ""


def test_build_documents_payload_extracts_each_file(tmp_path: Path):
    file_a = tmp_path / "a.txt"
    file_a.write_text("문서 A 본문", encoding="utf-8")
    file_b = tmp_path / "b.md"
    file_b.write_text("문서 B 본문", encoding="utf-8")

    payload = build_documents_payload([
        {"filename": "a.txt", "ext": ".txt", "save_path": str(file_a)},
        {"filename": "b.md", "ext": ".md", "save_path": str(file_b)},
    ])

    assert len(payload) == 2
    assert payload[0]["filename"] == "a.txt"
    assert payload[0]["text"] == "문서 A 본문"
    assert payload[1]["filename"] == "b.md"
    assert payload[1]["text"] == "문서 B 본문"


def test_build_documents_payload_truncates_oversized(tmp_path: Path):
    huge = tmp_path / "huge.txt"
    huge.write_text("X" * (_PER_DOC_TEXT_LIMIT + 5_000), encoding="utf-8")

    payload = build_documents_payload([
        {"filename": "huge.txt", "ext": ".txt", "save_path": str(huge)},
    ])
    assert len(payload[0]["text"]) <= _PER_DOC_TEXT_LIMIT


def test_build_documents_payload_handles_missing_file(tmp_path: Path):
    payload = build_documents_payload([
        {"filename": "ghost.txt", "ext": ".txt", "save_path": str(tmp_path / "ghost.txt")},
    ])
    assert payload[0]["filename"] == "ghost.txt"
    assert payload[0]["text"] == ""


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
