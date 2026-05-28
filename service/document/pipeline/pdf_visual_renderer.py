"""PDF → 비주얼 충실도 HTML 추출 파이프라인.

[DISABLED 2026-05-06]
설계: docs/superpowers/specs/2026-05-06-pdf-visual-fidelity-design.md
사유: pdfplumber 표 검출률이 낮은 PDF에서 깨짐 + LlamaParse markdown 렌더가 이미 양호.

extraction.py 의 `run_extraction_pipeline` 에서 이 모듈을 호출하지 않으나, 함수 정의는
보존되어 있어 추후 재활성화 시 import 만 추가하면 동작한다.

재활성화 방법:
  from .pdf_visual_renderer import process_pdf_visual_sync
  visual = await asyncio.to_thread(process_pdf_visual_sync, file_path, markdown_text)
  if visual.get("visual_html"):
      extraction_result["visual_html"] = visual["visual_html"]
"""
import html
import logging

import fitz  # PyMuPDF
import pdfplumber

logger = logging.getLogger(__name__)

# PyMuPDF span flags
_FLAG_ITALIC = 1 << 1
_FLAG_BOLD = 1 << 4

# 정렬 추론 임계값
_ALIGN_LEFT_RATIO = 0.4
_ALIGN_RIGHT_RATIO = 0.6
_ALIGN_CENTER_LINE_WIDTH_RATIO = 0.7


def _bbox_overlaps(inner: tuple, outer: tuple, tolerance: float = 5.0) -> bool:
    """inner의 중심점이 outer 안에 들어가는지(여유 tolerance px). 표-단락 분리용."""
    if not inner or not outer:
        return False
    cx = (inner[0] + inner[2]) / 2
    cy = (inner[1] + inner[3]) / 2
    return (
        outer[0] - tolerance <= cx <= outer[2] + tolerance
        and outer[1] - tolerance <= cy <= outer[3] + tolerance
    )


def _infer_align(line_bbox: tuple, page_width: float) -> str:
    """라인 bbox의 X중심 vs 페이지 너비로 left/center/right 추론."""
    if not line_bbox or page_width <= 0:
        return "left"
    x0, _, x1, _ = line_bbox
    line_center = (x0 + x1) / 2
    line_width = x1 - x0
    center_ratio = line_center / page_width

    if (
        _ALIGN_LEFT_RATIO <= center_ratio <= _ALIGN_RIGHT_RATIO
        and line_width < page_width * _ALIGN_CENTER_LINE_WIDTH_RATIO
    ):
        return "center"
    left_margin = x0
    right_margin = page_width - x1
    if center_ratio > _ALIGN_RIGHT_RATIO and right_margin < left_margin * 0.5:
        return "right"
    return "left"


def _color_to_css(color_int: int) -> str:
    """PyMuPDF의 정수 RGB(0xRRGGBB) → CSS rgb(...) 문자열. 검정은 빈 문자열."""
    if not color_int:
        return ""
    r = (color_int >> 16) & 0xFF
    g = (color_int >> 8) & 0xFF
    b = color_int & 0xFF
    if (r, g, b) == (0, 0, 0):
        return ""
    return f"rgb({r},{g},{b})"


def _span_style_key(span: dict) -> tuple:
    """단편화 mitigation: 인접 span이 같은 스타일이면 병합.
    키는 (bold, italic, color)로만 구분."""
    flags = span.get("flags", 0) or 0
    return (
        bool(flags & _FLAG_BOLD),
        bool(flags & _FLAG_ITALIC),
        span.get("color", 0) or 0,
    )


def _wrap_text(text: str, bold: bool, italic: bool, color: int) -> str:
    """텍스트에 굵기/기울임/색상 inline 적용."""
    if not text:
        return ""
    out = html.escape(text)
    color_css = _color_to_css(color)
    if color_css:
        out = f'<span style="color:{color_css}">{out}</span>'
    if italic:
        out = f"<em>{out}</em>"
    if bold:
        out = f"<strong>{out}</strong>"
    return out


def _line_to_html(line: dict, page_width: float) -> str:
    """PyMuPDF line dict → <p style="text-align:..."> HTML."""
    spans = line.get("spans") or []
    if not spans:
        return ""
    merged: list[tuple[tuple, str]] = []
    for sp in spans:
        text = sp.get("text", "") or ""
        if not text:
            continue
        key = _span_style_key(sp)
        if merged and merged[-1][0] == key:
            merged[-1] = (key, merged[-1][1] + text)
        else:
            merged.append((key, text))
    if not merged:
        return ""
    parts = [_wrap_text(t, k[0], k[1], k[2]) for k, t in merged]
    inner = "".join(parts)
    if not inner.strip():
        return ""
    align = _infer_align(line.get("bbox"), page_width)
    if align == "left":
        return f"<p>{inner}</p>"
    return f'<p style="text-align:{align}">{inner}</p>'


def _table_to_html(cells: list, col_widths_pct: list[float]) -> str:
    """pdfplumber 표 cells + 컬럼 비율(%) → HTML <table>."""
    if not cells:
        return ""
    parts = ['<table style="width:100%;table-layout:fixed;border-collapse:collapse">']
    if col_widths_pct:
        parts.append("<colgroup>")
        for w in col_widths_pct:
            parts.append(f'<col style="width:{w:.2f}%">')
        parts.append("</colgroup>")
    for row in cells:
        parts.append("<tr>")
        for cell in row:
            text = (cell or "").strip()
            cell_html = html.escape(text).replace("\n", "<br>")
            parts.append(f'<td style="border:1px solid #d1d5db;padding:6px 8px">{cell_html}</td>')
        parts.append("</tr>")
    parts.append("</table>")
    return "".join(parts)


def _count_markdown_tables(md: str) -> int:
    """GFM 표 개수 추정 — 구분선(|---|---|) 라인을 카운트."""
    if not md:
        return 0
    count = 0
    for line in md.split("\n"):
        s = line.strip()
        if not s.startswith("|"):
            continue
        body = s.strip("|").strip()
        if not body:
            continue
        cells = body.split("|")
        if cells and all(set(c.strip()) <= set("-:") for c in cells if c.strip()):
            count += 1
    return count


def _extract_table_regions(file_path: str) -> dict[int, list[dict]]:
    """pdfplumber로 페이지별 표 영역 추출."""
    out: dict[int, list[dict]] = {}
    try:
        with pdfplumber.open(file_path) as pdf:
            for page_idx, page in enumerate(pdf.pages):
                page_tables = []
                for table in page.find_tables():
                    bbox = table.bbox
                    cells = table.extract() or []
                    cols = list(getattr(table, "columns", None) or [])
                    col_widths_pct: list[float] = []
                    if cols and len(cols) >= 2:
                        total = cols[-1] - cols[0]
                        if total > 0:
                            for i in range(len(cols) - 1):
                                col_widths_pct.append((cols[i + 1] - cols[i]) / total * 100)
                    if not col_widths_pct and cells:
                        ncols = max((len(row) for row in cells), default=0)
                        if ncols > 0:
                            col_widths_pct = [100.0 / ncols] * ncols
                    page_tables.append({
                        "bbox": bbox,
                        "cells": cells,
                        "col_widths_pct": col_widths_pct,
                    })
                if page_tables:
                    out[page_idx] = page_tables
    except Exception as e:
        logger.warning(f"[visual] pdfplumber 표 추출 실패: {e}")
    return out


def process_pdf_visual_sync(file_path: str, markdown_text: str = "") -> dict:
    """PDF → 시각 충실도 HTML. 실패 시 {} 반환 → frontend가 markdown fallback.

    품질 게이트: pdfplumber가 표를 못 잡았는데 markdown엔 표가 있으면,
    각 셀이 단락으로 흩어지는 깨진 결과 발생 → 무효화하여 markdown fallback 강제.
    """
    try:
        table_regions_by_page = _extract_table_regions(file_path)
        doc = fitz.open(file_path)
        html_parts: list[str] = []

        for page_idx, page in enumerate(doc):
            page_width = float(page.rect.width)
            page_tables = table_regions_by_page.get(page_idx, [])
            page_table_bboxes = [t["bbox"] for t in page_tables]
            page_dict = page.get_text("dict")
            blocks = page_dict.get("blocks", []) or []
            tables_emitted: set[int] = set()

            for block in blocks:
                if block.get("type") != 0:
                    continue
                block_bbox = block.get("bbox")
                covering_table_idx = None
                for ti, tbb in enumerate(page_table_bboxes):
                    if _bbox_overlaps(block_bbox, tbb):
                        covering_table_idx = ti
                        break

                if covering_table_idx is not None:
                    if covering_table_idx not in tables_emitted:
                        tinfo = page_tables[covering_table_idx]
                        html_parts.append(_table_to_html(tinfo["cells"], tinfo["col_widths_pct"]))
                        tables_emitted.add(covering_table_idx)
                    continue

                for line in block.get("lines", []) or []:
                    line_html = _line_to_html(line, page_width)
                    if line_html:
                        html_parts.append(line_html)

            for ti, tinfo in enumerate(page_tables):
                if ti not in tables_emitted:
                    html_parts.append(_table_to_html(tinfo["cells"], tinfo["col_widths_pct"]))
                    tables_emitted.add(ti)

        doc.close()
        result_html = "\n".join(html_parts)

        md_table_count = _count_markdown_tables(markdown_text)
        visual_table_count = result_html.count("<table")
        if md_table_count > visual_table_count:
            logger.warning(
                f"[visual] 표 누락 감지 — markdown {md_table_count}개 vs visual {visual_table_count}개. "
                f"markdown fallback 강제."
            )
            return {}

        return {"visual_html": result_html}
    except Exception as e:
        logger.warning(f"[visual] process_pdf_visual_sync 실패 — markdown fallback: {e}")
        return {}
