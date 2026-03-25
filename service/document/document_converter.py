import markdown
import re
from html import escape as _html_escape
from bs4 import BeautifulSoup, NavigableString


# ---------------------------------------------------------------------------
# Delta → HTML 변환 (프론트 Quill Delta → AI 파이프라인용 HTML)
# ---------------------------------------------------------------------------

def delta_to_html(delta: dict) -> str:
    """Quill Delta ops → HTML 문자열 변환."""
    ops = delta.get("ops", [])
    if not ops:
        return ""

    lines: list[tuple[str, dict]] = []  # (inline_html, block_attrs)
    current_segments: list[str] = []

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
                # Quill 은 블록 서식을 단독 "\n" op의 attributes로 표현
                is_block_newline = insert.replace("\n", "") == ""
                block_attrs = attrs if is_block_newline else {}
                lines.append(("".join(current_segments), block_attrs))
                current_segments = []

    if current_segments:
        lines.append(("".join(current_segments), {}))

    return _render_lines_to_html(lines)


def _apply_inline_attrs(text: str, attrs: dict) -> str:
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


def _render_embed(insert: dict) -> str:
    if "image" in insert:
        src = _html_escape(str(insert["image"]))
        return f'<img src="{src}">'
    if "formula" in insert:
        return f'<span class="ql-formula">{_html_escape(str(insert["formula"]))}</span>'
    if "video" in insert:
        src = _html_escape(str(insert["video"]))
        return f'<iframe src="{src}"></iframe>'
    return ""


def _wrap_block(content: str, block_attrs: dict) -> str:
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


def _render_lines_to_html(lines: list[tuple[str, dict]]) -> str:
    html_parts: list[str] = []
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


# ---------------------------------------------------------------------------
# 기존 변환 함수들
# ---------------------------------------------------------------------------

def markdown_to_html(md_text: str) -> str:
    # mdx_math가 표 내부 수식을 잘 놓치므로, 확장 기능을 유지하되 설정을 보강합니다.
    extensions = ['extra', 'tables', 'mdx_math', 'nl2br']
    return markdown.markdown(md_text, extensions=extensions)

def html_to_delta(html_content: str) -> dict:
    """HTML → Quill Delta 변환. 프론트에 Delta 형식으로 응답할 때 사용."""
    soup = BeautifulSoup(html_content, 'html.parser')
    ops: list[dict] = []

    def _append_text(text: str, attrs: dict):
        """텍스트를 ops에 추가. 빈 attributes는 생략."""
        if not text:
            return
        # $수식$ 패턴 분리
        parts = re.split(r'(\$.*?\$)', text)
        for part in parts:
            if part.startswith('$') and part.endswith('$'):
                ops.append({"insert": {"formula": part.strip('$')}})
            elif part:
                op: dict = {"insert": part}
                if attrs:
                    op["attributes"] = {k: v for k, v in attrs.items() if v}
                ops.append(op)

    def _newline(block_attrs: dict | None = None):
        """블록 끝 줄바꿈 삽입."""
        op: dict = {"insert": "\n"}
        if block_attrs:
            op["attributes"] = block_attrs
        ops.append(op)

    def parse_node(node, attrs: dict | None = None):
        if attrs is None:
            attrs = {}

        for child in node.children:
            if isinstance(child, NavigableString):
                _append_text(str(child), attrs)
                continue

            tag = child.name

            # 수식: span.math / script[type=math/tex]
            if (tag == 'span' and 'math' in child.get('class', [])) or \
               (tag == 'script' and 'math/tex' in child.get('type', '')):
                ops.append({"insert": {"formula": child.get_text().strip('$')}})

            # 인라인 서식
            elif tag in ('strong', 'b'):
                parse_node(child, {**attrs, 'bold': True})
            elif tag in ('em', 'i'):
                parse_node(child, {**attrs, 'italic': True})
            elif tag == 'u':
                parse_node(child, {**attrs, 'underline': True})
            elif tag in ('s', 'del', 'strike'):
                parse_node(child, {**attrs, 'strike': True})
            elif tag == 'code' and child.parent and child.parent.name != 'pre':
                parse_node(child, {**attrs, 'code': True})
            elif tag == 'a':
                href = child.get('href', '')
                parse_node(child, {**attrs, 'link': href})

            # 블록 요소
            elif tag in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6'):
                parse_node(child, attrs)
                _newline({"header": int(tag[1])})
            elif tag == 'blockquote':
                parse_node(child, attrs)
                _newline({"blockquote": True})
            elif tag == 'pre':
                parse_node(child, attrs)
                _newline({"code-block": True})

            # 리스트
            elif tag in ('ul', 'ol'):
                list_type = "ordered" if tag == 'ol' else "bullet"
                for li in child.children:
                    if hasattr(li, 'name') and li.name == 'li':
                        parse_node(li, attrs)
                        _newline({"list": list_type})

            elif tag == 'p':
                parse_node(child, attrs)
                _newline()
            elif tag == 'br':
                _newline()

            # 임베드
            elif tag == 'img':
                src = child.get('src', '')
                if src:
                    ops.append({"insert": {"image": src}})
            elif tag == 'iframe':
                src = child.get('src', '')
                if src:
                    ops.append({"insert": {"video": src}})

            # 테이블
            elif tag == 'table':
                for row in child.find_all('tr'):
                    cols = row.find_all(['td', 'th'])
                    for idx, col in enumerate(cols):
                        parse_node(col, attrs)
                        if idx < len(cols) - 1:
                            _append_text(" | ", attrs)
                    _newline()

            # span (밑줄 등 style 속성 포함)
            elif tag == 'span':
                style = child.get('style', '')
                new_attrs = dict(attrs)
                if 'underline' in style:
                    new_attrs['underline'] = True
                if 'line-through' in style or 'strike' in style:
                    new_attrs['strike'] = True
                if 'color:' in style:
                    import re as _re
                    m = _re.search(r'color:\s*([^;]+)', style)
                    if m:
                        new_attrs['color'] = m.group(1).strip()
                if 'background' in style:
                    import re as _re
                    m = _re.search(r'background(?:-color)?:\s*([^;]+)', style)
                    if m:
                        new_attrs['background'] = m.group(1).strip()
                parse_node(child, new_attrs)

            # div 등 기타 컨테이너
            elif tag in ('div', 'section', 'article', 'main', 'header', 'footer'):
                parse_node(child, attrs)
                _newline()

            else:
                # 알 수 없는 태그는 자식만 순회
                parse_node(child, attrs)

    parse_node(soup)

    # 마지막 op가 줄바꿈이 아니면 추가
    if ops and not (isinstance(ops[-1].get("insert"), str) and ops[-1]["insert"].endswith("\n")):
        ops.append({"insert": "\n"})

    return {"ops": ops}


def remove_sentences_from_delta(delta: dict, sentences: list[str]) -> dict:
    """원본 Delta에서 특정 문장 텍스트만 제거하면서 서식(bold, size 등)을 보존.

    1) Delta ops에서 전체 plain text를 추출하고 각 문자의 (op_index, char_offset) 매핑 구축
    2) 삭제할 문장의 문자 인덱스 집합 계산
    3) 삭제 대상이 아닌 문자만 남겨서 새 ops 생성 (attributes 유지)
    """
    if not delta or not sentences:
        return delta

    ops = delta.get("ops", [])
    if not ops:
        return delta

    # Step 1: 전체 텍스트 + 문자별 (op_index, char_offset) 매핑
    entries: list[tuple[int, int]] = []  # (op_index, char_offset) — embed는 char_offset=-1
    full_text_parts: list[str] = []

    for op_idx, op in enumerate(ops):
        insert = op.get("insert")
        if isinstance(insert, str):
            for char_idx in range(len(insert)):
                entries.append((op_idx, char_idx))
                full_text_parts.append(insert[char_idx])
        elif isinstance(insert, dict):
            entries.append((op_idx, -1))
            full_text_parts.append("\uFFFC")

    full_text = "".join(full_text_parts)

    # Step 2: 삭제할 문자 인덱스 집합
    delete_set: set[int] = set()
    for sentence in sentences:
        s = sentence.strip()
        if not s:
            continue
        idx = full_text.find(s)
        if idx != -1:
            for k in range(idx, idx + len(s)):
                delete_set.add(k)

    if not delete_set:
        return delta

    # Step 3: op별로 유지할 문자 수집
    # op_idx → 유지할 문자 리스트 (string ops)
    op_kept_chars: dict[int, list[str]] = {}
    # op_idx → embed 유지 여부
    op_embed_keep: dict[int, bool] = {}

    for global_idx, (op_idx, char_offset) in enumerate(entries):
        keep = global_idx not in delete_set
        if char_offset == -1:  # embed
            op_embed_keep[op_idx] = keep
        else:
            if op_idx not in op_kept_chars:
                op_kept_chars[op_idx] = []
            if keep:
                op_kept_chars[op_idx].append(ops[op_idx]["insert"][char_offset])

    # Step 4: 새 ops 생성
    new_ops: list[dict] = []
    for op_idx, op in enumerate(ops):
        insert = op.get("insert")
        attrs = op.get("attributes")

        if isinstance(insert, str):
            kept = op_kept_chars.get(op_idx, [])
            if kept:
                new_op: dict = {"insert": "".join(kept)}
                if attrs:
                    new_op["attributes"] = dict(attrs)
                new_ops.append(new_op)

        elif isinstance(insert, dict):
            if op_embed_keep.get(op_idx, True):
                new_op = {"insert": insert}
                if attrs:
                    new_op["attributes"] = dict(attrs)
                new_ops.append(new_op)
        else:
            # retain 등 기타 op은 그대로
            new_ops.append(op)

    # 마지막이 줄바꿈으로 끝나도록 보장
    if new_ops and not (isinstance(new_ops[-1].get("insert"), str) and new_ops[-1]["insert"].endswith("\n")):
        new_ops.append({"insert": "\n"})

    return {"ops": new_ops}