"""delta_to_html 단독 테스트 (외부 의존성 없이 실행)."""
from html import escape as _html_escape


# --- 함수 직접 정의 (markdown 의존성 없이) ---

def _apply_inline_attrs(text, attrs):
    if attrs.get("code"):
        text = f"<code>{text}</code>"
    if attrs.get("bold"):
        text = f"<strong>{text}</strong>"
    if attrs.get("italic"):
        text = f"<em>{text}</em>"
    if attrs.get("underline"):
        text = f"<u>{text}</u>"
    if attrs.get("strike"):
        text = f"<s>{text}</s>"
    if attrs.get("link"):
        href = _html_escape(attrs["link"])
        text = f'<a href="{href}">{text}</a>'
    return text


def _render_embed(insert):
    if "image" in insert:
        return f'<img src="{_html_escape(str(insert["image"]))}">'
    if "formula" in insert:
        return f'<span class="ql-formula">{_html_escape(str(insert["formula"]))}</span>'
    if "video" in insert:
        return f'<iframe src="{_html_escape(str(insert["video"]))}"></iframe>'
    return ""


def _wrap_block(content, block_attrs):
    if not content:
        content = "<br>"
    header = block_attrs.get("header")
    if header and isinstance(header, int) and 1 <= header <= 6:
        return f"<h{header}>{content}</h{header}>"
    if block_attrs.get("blockquote"):
        return f"<blockquote>{content}</blockquote>"
    if block_attrs.get("code-block"):
        return f"<pre>{content}</pre>"
    return f"<p>{content}</p>"


def _render_lines_to_html(lines):
    html_parts = []
    i = 0
    while i < len(lines):
        content, block_attrs = lines[i]
        list_type = block_attrs.get("list")
        if list_type:
            tag = "ol" if list_type == "ordered" else "ul"
            html_parts.append(f"<{tag}>")
            while i < len(lines) and lines[i][1].get("list") == list_type:
                c, _ = lines[i]
                html_parts.append(f"<li>{c or ''}</li>")
                i += 1
            html_parts.append(f"</{tag}>")
        else:
            html_parts.append(_wrap_block(content, block_attrs))
            i += 1
    return "\n".join(html_parts)


def delta_to_html(delta):
    ops = delta.get("ops", [])
    if not ops:
        return ""
    lines = []
    current_segments = []
    for op in ops:
        insert = op.get("insert")
        attrs = op.get("attributes") or {}
        if isinstance(insert, dict):
            embed_html = _render_embed(insert)
            if embed_html:
                current_segments.append(embed_html)
            continue
        if not isinstance(insert, str):
            continue
        parts = insert.split("\n")
        for i, part in enumerate(parts):
            if part:
                current_segments.append(_apply_inline_attrs(_html_escape(part), attrs))
            if i < len(parts) - 1:
                is_block_newline = insert.replace("\n", "") == ""
                block_attrs = attrs if is_block_newline else {}
                lines.append(("".join(current_segments), block_attrs))
                current_segments = []
    if current_segments:
        lines.append(("".join(current_segments), {}))
    return _render_lines_to_html(lines)


# ============ 테스트 ============

def test_basic_text():
    delta = {"ops": [{"insert": "Hello World\n"}]}
    result = delta_to_html(delta)
    print(f"[Test 1] 기본 텍스트: {result}")
    assert "<p>" in result and "Hello World" in result


def test_header():
    delta = {"ops": [
        {"insert": "제목입니다"},
        {"insert": "\n", "attributes": {"header": 1}},
        {"insert": "본문입니다\n"},
    ]}
    result = delta_to_html(delta)
    print(f"[Test 2] 헤더: {result}")
    assert "<h1>제목입니다</h1>" in result
    assert "<p>본문입니다</p>" in result


def test_bold_italic():
    delta = {"ops": [
        {"insert": "볼드", "attributes": {"bold": True}},
        {"insert": " 일반 "},
        {"insert": "이탤릭", "attributes": {"italic": True}},
        {"insert": "\n"},
    ]}
    result = delta_to_html(delta)
    print(f"[Test 3] Bold+Italic: {result}")
    assert "<strong>볼드</strong>" in result
    assert "<em>이탤릭</em>" in result


def test_bullet_list():
    delta = {"ops": [
        {"insert": "항목 1"},
        {"insert": "\n", "attributes": {"list": "bullet"}},
        {"insert": "항목 2"},
        {"insert": "\n", "attributes": {"list": "bullet"}},
        {"insert": "일반 문단\n"},
    ]}
    result = delta_to_html(delta)
    print(f"[Test 4] 리스트:\n{result}")
    assert "<ul>" in result
    assert "<li>항목 1</li>" in result
    assert "<li>항목 2</li>" in result
    assert "</ul>" in result
    assert "<p>일반 문단</p>" in result


def test_ordered_list():
    delta = {"ops": [
        {"insert": "첫째"},
        {"insert": "\n", "attributes": {"list": "ordered"}},
        {"insert": "둘째"},
        {"insert": "\n", "attributes": {"list": "ordered"}},
    ]}
    result = delta_to_html(delta)
    print(f"[Test 5] 순서 리스트: {result}")
    assert "<ol>" in result and "</ol>" in result


def test_image_embed():
    delta = {"ops": [
        {"insert": "이미지: "},
        {"insert": {"image": "https://example.com/img.png"}},
        {"insert": "\n"},
    ]}
    result = delta_to_html(delta)
    print(f"[Test 6] 이미지: {result}")
    assert "<img" in result and "example.com" in result


def test_formula_embed():
    delta = {"ops": [
        {"insert": "수식: "},
        {"insert": {"formula": "E=mc^2"}},
        {"insert": "\n"},
    ]}
    result = delta_to_html(delta)
    print(f"[Test 7] 수식: {result}")
    assert "ql-formula" in result and "E=mc^2" in result


def test_empty_delta():
    assert delta_to_html({"ops": []}) == ""
    assert delta_to_html({}) == ""
    print("[Test 8] 빈 Delta: OK")


def test_complex_document():
    delta = {"ops": [
        {"insert": "프로젝트 보고서"},
        {"insert": "\n", "attributes": {"header": 1}},
        {"insert": "이 문서는 "},
        {"insert": "중요한", "attributes": {"bold": True}},
        {"insert": " 내용을 담고 있습니다.\n"},
        {"insert": "첫 번째 항목"},
        {"insert": "\n", "attributes": {"list": "ordered"}},
        {"insert": "두 번째 항목"},
        {"insert": "\n", "attributes": {"list": "ordered"}},
        {"insert": "결론입니다.\n"},
    ]}
    result = delta_to_html(delta)
    print(f"[Test 9] 복합 문서:\n{result}")
    assert "<h1>프로젝트 보고서</h1>" in result
    assert "<strong>중요한</strong>" in result
    assert "<ol>" in result
    assert "<li>첫 번째 항목</li>" in result
    assert "<p>결론입니다.</p>" in result


def test_blockquote():
    delta = {"ops": [
        {"insert": "인용문입니다"},
        {"insert": "\n", "attributes": {"blockquote": True}},
    ]}
    result = delta_to_html(delta)
    print(f"[Test 10] 인용문: {result}")
    assert "<blockquote>인용문입니다</blockquote>" in result


def test_code_block():
    delta = {"ops": [
        {"insert": "print('hello')"},
        {"insert": "\n", "attributes": {"code-block": True}},
    ]}
    result = delta_to_html(delta)
    print(f"[Test 11] 코드블록: {result}")
    assert "<pre>" in result


def test_link():
    delta = {"ops": [
        {"insert": "구글", "attributes": {"link": "https://google.com"}},
        {"insert": "\n"},
    ]}
    result = delta_to_html(delta)
    print(f"[Test 12] 링크: {result}")
    assert '<a href="https://google.com">구글</a>' in result


if __name__ == "__main__":
    tests = [
        test_basic_text,
        test_header,
        test_bold_italic,
        test_bullet_list,
        test_ordered_list,
        test_image_embed,
        test_formula_embed,
        test_empty_delta,
        test_complex_document,
        test_blockquote,
        test_code_block,
        test_link,
    ]
    passed = 0
    failed = 0
    for t in tests:
        try:
            t()
            passed += 1
        except AssertionError as e:
            print(f"  FAILED: {t.__name__} - {e}")
            failed += 1
        except Exception as e:
            print(f"  ERROR: {t.__name__} - {e}")
            failed += 1

    print(f"\n=== 결과: {passed} passed, {failed} failed ===")
