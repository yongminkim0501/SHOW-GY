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
    """SgDividerBlot 으로 박히는 1급 콘텐츠 divider.

    프론트 (`summary/dividerBlot.ts`) 의 BlockEmbed 와 짝이 맞아야 한다:
      blotName = "divider", insert op = {"divider": True}
    BlockEmbed 자체가 한 줄을 차지하지만, 안전하게 다음 라인 분리를 위해 줄바꿈도 함께 push.
    """
    ops.append({"insert": {"divider": True}})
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


def _block_is_empty(block: dict) -> bool:
    """블록이 시각적으로 빈지 판정 (정규화 시 제거 대상)."""
    btype = block.get("type")
    if btype == "paragraph":
        text = str(block.get("text") or "").strip()
        runs = block.get("runs") or []
        runs_text = "".join(
            str(r.get("text") or "") for r in runs if isinstance(r, dict)
        ).strip()
        return not (text or runs_text)
    if btype in ("bullet_list", "ordered_list"):
        items = [str(i).strip() for i in (block.get("items") or []) if str(i).strip()]
        return not items
    if btype == "heading":
        return not str(block.get("text") or "").strip()
    if btype == "blockquote":
        return not str(block.get("text") or "").strip()
    if btype == "table":
        rows = block.get("rows") or []
        return not any(any(str(c).strip() for c in (r or [])) for r in rows)
    return False


def _normalize_blocks(blocks: list[dict]) -> list[dict]:
    """LLM 출력 시각 정리 — system prompt 만으로 못 잡는 케이스를 코드 단에서 한 번 더.

    규칙:
    1. 빈 블록 제거.
    2. bullet/ordered list item 이 1개면 paragraph 로 흡수.
    3. 행이 2개 이하 또는 열이 1개인 table → bullet_list 로 변환 (시각적 표 가치 없음).
    4. 두 번째 이후 H2 직전에 divider 블록 자동 삽입 — 섹션 시각 구분 (콘텐츠로 박혀 PDF/외부 보존).
       단 *직전 블록이 이미 divider 거나 heading* 이면 중복 삽입 안 함.
    """
    cleaned: list[dict] = []
    h2_count = 0
    for b in blocks:
        if not isinstance(b, dict):
            continue
        if _block_is_empty(b):
            continue

        btype = b.get("type")

        # 단일 item bullet/ordered → paragraph
        if btype in ("bullet_list", "ordered_list"):
            items = [str(i).strip() for i in (b.get("items") or []) if str(i).strip()]
            if len(items) == 1:
                cleaned.append({"type": "paragraph", "text": items[0]})
                continue
            b = {"type": btype, "items": items}

        # 1열 또는 2행 이하 table → bullet_list 로 강등 (시각적 표 가치 없음)
        if btype == "table":
            rows = [
                [str(c).strip() for c in (r or [])]
                for r in (b.get("rows") or [])
                if any(str(c).strip() for c in (r or []))
            ]
            n_rows = len(rows)
            n_cols = max((len(r) for r in rows), default=0)
            if n_rows <= 2 or n_cols <= 1:
                flat = [" ".join([c for c in r if c]) for r in rows]
                flat = [s for s in flat if s]
                if len(flat) == 1:
                    cleaned.append({"type": "paragraph", "text": flat[0]})
                elif flat:
                    cleaned.append({"type": "bullet_list", "items": flat})
                continue
            b = {"type": "table", "rows": rows}

        # H2 자동 divider 임시 비활성 — DividerBlot 호환성 확인 후 재활성.
        # CSS border-bottom 으로 시각 구분 유지.
        # (이전 로직: 두 번째 H2 직전에 {"type":"divider"} 삽입)

        cleaned.append(b)

    return cleaned


def summary_json_to_delta(summary: dict) -> dict:
    """{title, blocks} → Quill Delta {ops: [...]}.

    title 은 H1 heading 으로 자동 변환되어 최상단에 들어간다.
    blocks 는 _normalize_blocks 로 시각 정리 후 렌더링.
    """
    ops: list[dict] = []

    title = str(summary.get("title") or "").strip()
    if title:
        _render_heading(ops, {"type": "heading", "level": 1, "text": title})

    raw_blocks = summary.get("blocks") or []
    if not isinstance(raw_blocks, list):
        raw_blocks = []

    # title 중복 헤딩 사전 제거
    filtered: list[dict] = []
    for block in raw_blocks:
        if not isinstance(block, dict):
            continue
        if (
            title
            and block.get("type") == "heading"
            and int(block.get("level", 2) or 2) == 1
            and str(block.get("text") or "").strip() == title
        ):
            continue
        filtered.append(block)

    blocks = _normalize_blocks(filtered)
    for block in blocks:
        renderer = _BLOCK_RENDERERS.get(block.get("type"))
        if renderer is None:
            continue
        renderer(ops, block)

    # Quill 은 마지막에 항상 "\n" 으로 끝나야 함 — 보장
    if not ops or not (isinstance(ops[-1].get("insert"), str) and ops[-1]["insert"].endswith("\n")):
        ops.append({"insert": "\n"})

    return {"ops": ops}
