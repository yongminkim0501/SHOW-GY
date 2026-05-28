"""summary_json_to_delta 단위 테스트."""
import pytest

from service.document.converter.summary_delta_converter import summary_json_to_delta


def _insert_strings(ops):
    return [op["insert"] for op in ops if isinstance(op.get("insert"), str)]


def _find_block_op(ops, key):
    """{"insert":"\\n","attributes":{key:...}} 형태의 블록 op들 반환."""
    return [
        op for op in ops
        if op.get("insert") == "\n"
        and isinstance(op.get("attributes"), dict)
        and key in op["attributes"]
    ]


def test_empty_input_returns_trailing_newline():
    delta = summary_json_to_delta({})
    assert delta["ops"][-1] == {"insert": "\n"}


def test_title_becomes_h1():
    delta = summary_json_to_delta({"title": "테스트 제목", "blocks": []})
    ops = delta["ops"]
    # 첫 op는 텍스트, 두 번째는 H1 newline
    assert ops[0]["insert"] == "테스트 제목"
    assert ops[1]["insert"] == "\n"
    assert ops[1]["attributes"]["header"] == 1


def test_title_h1_not_duplicated_when_first_block_repeats_it():
    """title 과 동일한 H1 블록이 또 있으면 중복 방지."""
    delta = summary_json_to_delta({
        "title": "동일 제목",
        "blocks": [
            {"type": "heading", "level": 1, "text": "동일 제목"},
            {"type": "paragraph", "runs": [{"text": "본문"}]},
        ],
    })
    headers = _find_block_op(delta["ops"], "header")
    # H1 은 단 한 번만
    h1_count = sum(1 for h in headers if h["attributes"]["header"] == 1)
    assert h1_count == 1


def test_heading_level_clamped_to_1_3():
    delta = summary_json_to_delta({
        "blocks": [
            {"type": "heading", "level": 5, "text": "L5"},
            {"type": "heading", "level": 0, "text": "L0"},
            {"type": "heading", "level": "abc", "text": "Bad"},
        ],
    })
    headers = _find_block_op(delta["ops"], "header")
    levels = [h["attributes"]["header"] for h in headers]
    assert all(1 <= lv <= 3 for lv in levels)


def test_paragraph_with_runs_emits_inline_attrs():
    delta = summary_json_to_delta({
        "blocks": [
            {"type": "paragraph", "runs": [
                {"text": "보통 "},
                {"text": "굵게", "bold": True},
                {"text": " 그리고 "},
                {"text": "이탤릭", "italic": True},
            ]},
        ],
    })
    ops = delta["ops"]
    # bold 와 italic 이 각각 적용된 op 가 있어야 함
    bold_ops = [op for op in ops if op.get("attributes", {}).get("bold")]
    italic_ops = [op for op in ops if op.get("attributes", {}).get("italic")]
    assert len(bold_ops) == 1
    assert bold_ops[0]["insert"] == "굵게"
    assert len(italic_ops) == 1
    assert italic_ops[0]["insert"] == "이탤릭"


def test_paragraph_fallback_to_text_when_no_runs():
    delta = summary_json_to_delta({
        "blocks": [{"type": "paragraph", "text": "fallback 본문"}],
    })
    inserts = _insert_strings(delta["ops"])
    assert "fallback 본문" in inserts


def test_bullet_list_emits_list_attribute():
    delta = summary_json_to_delta({
        "blocks": [
            {"type": "bullet_list", "items": ["첫째", "둘째", "셋째"]},
        ],
    })
    list_ops = _find_block_op(delta["ops"], "list")
    assert len(list_ops) == 3
    assert all(op["attributes"]["list"] == "bullet" for op in list_ops)


def test_ordered_list_emits_ordered_attribute():
    delta = summary_json_to_delta({
        "blocks": [
            {"type": "ordered_list", "items": ["하나", "둘"]},
        ],
    })
    list_ops = _find_block_op(delta["ops"], "list")
    assert len(list_ops) == 2
    assert all(op["attributes"]["list"] == "ordered" for op in list_ops)


def test_blockquote_emits_blockquote_attribute_per_line():
    delta = summary_json_to_delta({
        "blocks": [
            {"type": "blockquote", "text": "첫 줄\n둘째 줄"},
        ],
    })
    bq_ops = _find_block_op(delta["ops"], "blockquote")
    assert len(bq_ops) == 2


def test_table_emits_marker_block():
    delta = summary_json_to_delta({
        "blocks": [
            {"type": "table", "rows": [
                ["분기", "매출"],
                ["Q1", "12억"],
                ["Q2", "15억"],
            ]},
        ],
    })
    inserts = _insert_strings(delta["ops"])
    joined = "\n".join(inserts)
    assert "::table" in joined
    assert "::endtable" in joined
    assert "분기 | 매출" in joined
    assert "Q1 | 12억" in joined


def test_table_pipe_inside_cell_escaped():
    delta = summary_json_to_delta({
        "blocks": [
            {"type": "table", "rows": [["a|b", "c"]]},
        ],
    })
    inserts = "".join(s for s in _insert_strings(delta["ops"]))
    assert "a∣b" in inserts  # 셀 안의 '|' 는 시각 대체 문자로 변환


def test_divider_emits_visible_separator():
    delta = summary_json_to_delta({
        "blocks": [{"type": "divider"}],
    })
    inserts = _insert_strings(delta["ops"])
    assert any("─" in s for s in inserts)


def test_paragraph_runs_link_and_code_inline():
    delta = summary_json_to_delta({
        "blocks": [
            {"type": "paragraph", "runs": [
                {"text": "참고: "},
                {"text": "여기 클릭", "link": "https://example.com"},
                {"text": " — "},
                {"text": "snippet()", "code": True},
            ]},
        ],
    })
    ops = delta["ops"]
    link_op = next(op for op in ops if op.get("attributes", {}).get("link"))
    code_op = next(op for op in ops if op.get("attributes", {}).get("code"))
    assert link_op["insert"] == "여기 클릭"
    assert link_op["attributes"]["link"] == "https://example.com"
    assert code_op["insert"] == "snippet()"


def test_list_filters_empty_and_coerces_non_string():
    delta = summary_json_to_delta({
        "blocks": [
            {"type": "bullet_list", "items": ["valid", "", "  ", 42, None, "끝"]},
        ],
    })
    list_ops = _find_block_op(delta["ops"], "list")
    inserts = _insert_strings(delta["ops"])
    # 빈 문자열/공백은 제거, 숫자는 문자열로 변환되어 포함됨
    assert len(list_ops) == 3
    assert "valid" in inserts
    assert "42" in inserts
    assert "끝" in inserts


def test_paragraph_with_only_empty_runs_emits_blank_line():
    """모든 run 텍스트가 비어 있어도 paragraph 자체는 \\n 로 닫혀야 함."""
    delta = summary_json_to_delta({
        "blocks": [
            {"type": "paragraph", "runs": [{"text": ""}, {"text": "   "}]},
        ],
    })
    # title 도 없으므로 ops 마지막에 \n 만 남음
    assert delta["ops"][-1]["insert"].endswith("\n")


def test_blocks_emitted_in_order():
    """ops 순서가 입력 blocks 순서를 따르는지 — text op 기준."""
    delta = summary_json_to_delta({
        "blocks": [
            {"type": "heading", "level": 2, "text": "A"},
            {"type": "paragraph", "runs": [{"text": "B"}]},
            {"type": "bullet_list", "items": ["C"]},
        ],
    })
    text_ops = [op["insert"] for op in delta["ops"] if isinstance(op.get("insert"), str) and op["insert"] != "\n"]
    # H1 title 없음 → 순서: A, B, C
    assert text_ops == ["A", "B", "C"]


def test_table_with_empty_rows_skipped():
    delta = summary_json_to_delta({
        "blocks": [
            {"type": "table", "rows": [[], ["", "  "], ["진짜", "데이터"]]},
        ],
    })
    inserts = "".join(s for s in _insert_strings(delta["ops"]))
    assert "::table" in inserts  # 유효한 행이 있으므로 마커 출력
    assert "진짜 | 데이터" in inserts
    # 완전히 빈 행은 출력되지 않아야 함
    assert " | " not in inserts.replace("진짜 | 데이터", "")  # 다른 빈 ' | ' 없음


def test_table_with_no_valid_rows_omitted():
    delta = summary_json_to_delta({
        "blocks": [
            {"type": "table", "rows": [[], ["", ""]]},
            {"type": "paragraph", "runs": [{"text": "다음"}]},
        ],
    })
    inserts = "".join(s for s in _insert_strings(delta["ops"]))
    # 유효한 행이 하나도 없으면 마커조차 출력 안 됨
    assert "::table" not in inserts
    assert "다음" in inserts


def test_non_dict_blocks_silently_skipped():
    delta = summary_json_to_delta({
        "blocks": [
            "string-block",
            None,
            42,
            {"type": "paragraph", "runs": [{"text": "정상"}]},
        ],
    })
    inserts = _insert_strings(delta["ops"])
    assert "정상" in inserts


def test_block_without_type_ignored():
    delta = summary_json_to_delta({
        "blocks": [
            {"text": "no type field"},
            {"type": "paragraph", "runs": [{"text": "yes"}]},
        ],
    })
    inserts = _insert_strings(delta["ops"])
    assert "no type field" not in inserts
    assert "yes" in inserts


def test_unknown_block_type_ignored():
    delta = summary_json_to_delta({
        "blocks": [
            {"type": "alien", "text": "무시되어야 함"},
            {"type": "paragraph", "runs": [{"text": "정상"}]},
        ],
    })
    inserts = _insert_strings(delta["ops"])
    assert "무시되어야 함" not in inserts
    assert "정상" in inserts


def test_full_pipeline_realistic_summary():
    delta = summary_json_to_delta({
        "title": "2024 실적 요약",
        "blocks": [
            {"type": "heading", "level": 2, "text": "핵심 요약"},
            {"type": "bullet_list", "items": [
                "매출 +23%",
                "신규 고객 412곳",
            ]},
            {"type": "heading", "level": 2, "text": "매출 추이"},
            {"type": "table", "rows": [["분기", "매출"], ["Q1", "12억"], ["Q2", "15억"]]},
            {"type": "paragraph", "runs": [
                {"text": "Q3 폭발적 성장은 "},
                {"text": "신제품 X", "bold": True},
                {"text": " 출시 효과."},
            ]},
            {"type": "blockquote", "text": "Q4 가이던스는 +18%"},
            {"type": "divider"},
        ],
    })
    ops = delta["ops"]

    # 마지막은 항상 newline
    assert isinstance(ops[-1]["insert"], str) and ops[-1]["insert"].endswith("\n")

    # 헤더 수: H1(타이틀) + H2(핵심요약) + H2(매출추이) = 3
    headers = _find_block_op(ops, "header")
    assert len(headers) == 3

    # 리스트: bullet 2개
    lists = _find_block_op(ops, "list")
    assert len(lists) == 2

    # 인용구: 1개 라인
    bqs = _find_block_op(ops, "blockquote")
    assert len(bqs) == 1

    # 표 마커
    inserts = _insert_strings(ops)
    assert any("::table" in s for s in inserts)
    assert any("::endtable" in s for s in inserts)

    # bold 강조
    assert any(op.get("attributes", {}).get("bold") for op in ops)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
