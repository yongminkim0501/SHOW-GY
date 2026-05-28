"""summarize_service 의 JSON 출력 → Quill Delta 변환.

입력 스키마 (summarize_service.SYSTEM_PROMPT 와 동일):
{
  "title": str,
  "blocks": [
    {"type":"heading","level":1|2|3,"text":"..."},
    {"type":"paragraph","runs":[{"text":"...","bold":false,"italic":false}, ...]},
    {"type":"bullet_list","items":["...","..."]},
    {"type":"ordered_list","items":["...","..."]},
    {"type":"table","rows":[["헤더1","헤더2"],["값1","값2"]]},
    {"type":"blockquote","text":"..."},
    {"type":"divider"}
  ]
}

출력: Quill Delta dict {"ops": [...]}.
표는 프론트의 ::table/::endtable 마커 (parseTableSyntax.ts 와 호환) 로 출력 — 사용자가 편집 근처 진입 시 실제 Quill 표로 자동 변환됨.
"""
from __future__ import annotations

from typing import Any


_INLINE_KEYS = ("bold", "italic", "underline", "strike", "code", "link")


def _inline_attrs(run: dict) -> dict:
    """run dict 에서 Quill 인라인 attribute 만 추출."""
    attrs: dict[str, Any] = {}
    for key in _INLINE_KEYS:
        val = run.get(key)
        if val:
            attrs[key] = val
    return attrs


def _push_text(ops: list[dict], text: str, attrs: dict | None = None) -> None:
    """텍스트 insert op 추가. 빈 텍스트는 무시. \n 이 섞여 있어도 안전하게 처리."""
    if not text:
        return
    op: dict[str, Any] = {"insert": text}
    if attrs:
        op["attributes"] = dict(attrs)
    ops.append(op)


def _push_newline(ops: list[dict], block_attrs: dict | None = None) -> None:
    """블록 끝 줄바꿈 op. block_attrs 가 있으면 Quill 의 블록 서식으로 인식됨."""
    op: dict[str, Any] = {"insert": "\n"}
    if block_attrs:
        op["attributes"] = dict(block_attrs)
    ops.append(op)


def _render_heading(ops: list[dict], block: dict) -> None:
    text = str(block.get("text") or "").strip()
    if not text:
        return
    raw_level = block.get("level", 2)
    try:
        level = int(raw_level)
    except (TypeError, ValueError):
        level = 2
    level = max(1, min(3, level))
    _push_text(ops, text)
    _push_newline(ops, {"header": level})


def _render_paragraph(ops: list[dict], block: dict) -> None:
    runs = block.get("runs")
    if not isinstance(runs, list) or not runs:
        # text 로 fallback
        text = str(block.get("text") or "").strip()
        if not text:
            _push_newline(ops)
            return
        _push_text(ops, text)
        _push_newline(ops)
        return

    pushed_any = False
    for run in runs:
        if not isinstance(run, dict):
            continue
        text = str(run.get("text") or "")
        if not text:
            continue
        _push_text(ops, text, _inline_attrs(run))
        pushed_any = True
    if not pushed_any:
        # runs 가 비었으면 빈 단락
        pass
    _push_newline(ops)


def _render_list(ops: list[dict], block: dict, list_type: str) -> None:
    items = block.get("items")
    if not isinstance(items, list):
        return
    for item in items:
        text = str(item or "").strip()
        if not text:
            continue
        _push_text(ops, text)
        _push_newline(ops, {"list": list_type})


def _render_blockquote(ops: list[dict], block: dict) -> None:
    text = str(block.get("text") or "").strip()
    if not text:
        return
    # 여러 줄이면 라인별로 blockquote 적용 (Quill 은 줄 단위 블록 서식)
    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue
        _push_text(ops, line)
        _push_newline(ops, {"blockquote": True})


def _render_table(ops: list[dict], block: dict) -> None:
    """프론트(parseTableSyntax.ts)가 인식하는 ::table ... ::endtable 마커로 출력.
    행은 ' | ' 구분, 최대 10열까지 의미 있음. 사용자가 편집 진입 시 실제 Quill 표로 변환됨.
    """
    rows = block.get("rows")
    if not isinstance(rows, list) or not rows:
        return

    # 빈 행/셀 제거 + 문자열화
    cleaned: list[list[str]] = []
    for row in rows:
        if not isinstance(row, list):
            continue
        cells = [str(c if c is not None else "").strip().replace("\n", " ") for c in row]
        if any(cells):
            cleaned.append(cells)
    if not cleaned:
        return

    _push_text(ops, "::table")
    _push_newline(ops)
    for row in cleaned:
        # cell 안에 '|' 가 있으면 표가 깨지므로 시각적으로 유사한 문자로 치환
        safe_cells = [c.replace("|", "∣") for c in row]
        _push_text(ops, " | ".join(safe_cells))
        _push_newline(ops)
    _push_text(ops, "::endtable")
    _push_newline(ops)


def _render_divider(ops: list[dict]) -> None:
    _push_text(ops, "───")
    _push_newline(ops)


_BLOCK_RENDERERS = {
    "heading": _render_heading,
    "paragraph": _render_paragraph,
    "bullet_list": lambda ops, b: _render_list(ops, b, "bullet"),
    "ordered_list": lambda ops, b: _render_list(ops, b, "ordered"),
    "blockquote": _render_blockquote,
    "table": _render_table,
    "divider": lambda ops, b: _render_divider(ops),
}


def summary_json_to_delta(summary: dict) -> dict:
    """{title, blocks} → Quill Delta {ops: [...]}.

    title 은 H1 heading 으로 자동 변환되어 최상단에 들어간다.
    """
    ops: list[dict] = []

    title = str(summary.get("title") or "").strip()
    if title:
        _render_heading(ops, {"type": "heading", "level": 1, "text": title})

    blocks = summary.get("blocks") or []
    if isinstance(blocks, list):
        for block in blocks:
            if not isinstance(block, dict):
                continue
            block_type = block.get("type")
            # title 을 이미 H1 으로 넣었으므로, 첫 블록이 같은 H1 텍스트면 중복 방지
            if (
                title
                and block_type == "heading"
                and int(block.get("level", 2) or 2) == 1
                and str(block.get("text") or "").strip() == title
            ):
                continue
            renderer = _BLOCK_RENDERERS.get(block_type)
            if renderer is None:
                continue
            renderer(ops, block)

    # Quill 은 마지막에 항상 "\n" 으로 끝나야 함 — 보장
    if not ops or not (isinstance(ops[-1].get("insert"), str) and ops[-1]["insert"].endswith("\n")):
        ops.append({"insert": "\n"})

    return {"ops": ops}
