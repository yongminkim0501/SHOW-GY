"""PDF → 본문 markdown + 메타데이터 동기 추출.

전략:
  1. LlamaParse (premium_mode, ko) 로 markdown 추출 시도
  2. 실패 또는 키 미설정 시 PyMuPDF 로 폰트크기 기반 heading 인식 + 표/수식 처리
  3. pdfplumber 로 폰트/마진/페이지 크기 메타데이터 보강

`process_pdf_sync` 가 외부 진입점. extraction.py 의 `run_extraction_pipeline` 에서
asyncio.to_thread 로 호출 (sync 작업이라 background thread 위임).

수식 OCR 은 AI 서버의 `/api/v1/evaluator/ocr-math` 를 동기 httpx 로 호출.
"""
import logging
import os
from typing import Any

import fitz  # PyMuPDF
import httpx
import pdfplumber

from core.config import settings

logger = logging.getLogger(__name__)


def _extract_text_with_llamaparse(file_path: str) -> str:
    """LlamaParse API로 PDF → markdown.
    LLAMA_CLOUD_API_KEY 없으면 빈 문자열 → 호출부에서 PyMuPDF fallback.
    """
    api_key = os.getenv("LLAMA_CLOUD_API_KEY", "").strip()
    if not api_key:
        return ""

    try:
        from llama_parse import LlamaParse
        parser = LlamaParse(
            api_key=api_key,
            result_type="markdown",
            verbose=False,
            language="ko",
            premium_mode=True,  # 수식 LaTeX + 표/이미지 정확도 향상
        )
        documents = parser.load_data(file_path)
        if not documents:
            logger.warning("[LlamaParse] 빈 결과")
            return ""
        full_text = "\n\n".join(doc.text for doc in documents if doc.text)
        logger.info(f"[LlamaParse] 추출 성공: 길이={len(full_text)}")
        return full_text
    except Exception as e:
        logger.error(f"[LlamaParse] 추출 실패: {e}")
        return ""


# ─── PyMuPDF 보조 함수들 ──────────────────────────────────────

def _is_sidebar_block(block: dict, page_width: float, page_height: float) -> bool:
    """arxiv 사이드바처럼 페이지 가장자리에 세로로 쓰인 블록 감지."""
    bbox = block.get("bbox", [0, 0, 0, 0])
    x0, y0, x1, y1 = bbox
    width = x1 - x0
    height = y1 - y0
    if width < page_width * 0.05 and height > page_height * 0.3:
        return True
    return False


# 수학 폰트 패턴 (LaTeX Computer Modern 등)
_MATH_FONT_PATTERNS = (
    "CMSY", "CMMI", "CMEX", "CMMIB", "CMBX",
    "MSAM", "MSBM",
    "SymbolMT", "Symbol",
    "STIX", "STIXMath",
    "MathJax",
    "ItalicMT",
)


def _is_math_span(span: dict) -> bool:
    font = span.get("font", "")
    return any(pat in font for pat in _MATH_FONT_PATTERNS)


def _is_math_line(spans: list) -> bool:
    """라인의 spans 중 수학 폰트가 다수면 수식 라인으로 간주.
    - 수학 폰트 60% 이상 + 일반 텍스트 30자 이하 (저자명/영어 본문 제외).
    """
    if not spans:
        return False
    math_count = sum(1 for s in spans if _is_math_span(s))
    if math_count < len(spans) * 0.6:
        return False
    non_math_text = "".join(
        s.get("text", "") for s in spans if not _is_math_span(s)
    ).strip()
    if len(non_math_text) > 30:
        return False
    return True


def _table_to_markdown(rows: list) -> str:
    """2D 리스트(셀 데이터)를 markdown table 문자열로 변환."""
    cleaned = []
    for row in rows:
        normalized = [(c or "").replace("\n", " ").strip() for c in row]
        if any(normalized):
            cleaned.append(normalized)
    if not cleaned:
        return ""
    max_cols = max(len(row) for row in cleaned)
    cleaned = [row + [""] * (max_cols - len(row)) for row in cleaned]
    if max_cols == 0:
        return ""
    if max_cols == 1:
        return "\n".join(row[0] for row in cleaned if row[0])
    header = cleaned[0]
    separator = ["---"] * max_cols
    body = cleaned[1:] if len(cleaned) > 1 else []
    md_lines = ["| " + " | ".join(header) + " |", "| " + " | ".join(separator) + " |"]
    for row in body:
        md_lines.append("| " + " | ".join(row) + " |")
    return "\n".join(md_lines)


def _bbox_overlaps(a: list, b: list, threshold: float = 0.5) -> bool:
    """두 bbox가 threshold 이상 겹치는지 확인."""
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    ix0 = max(ax0, bx0)
    iy0 = max(ay0, by0)
    ix1 = min(ax1, bx1)
    iy1 = min(ay1, by1)
    if ix1 <= ix0 or iy1 <= iy0:
        return False
    inter_area = (ix1 - ix0) * (iy1 - iy0)
    a_area = max(1.0, (ax1 - ax0) * (ay1 - ay0))
    return (inter_area / a_area) >= threshold


def _filter_useful_tables(tables, page_width: float, page_height: float):
    """의미 있는 표만 골라내기.
    - 페이지의 85% 이상을 차지하는 wrapper 테이블 제외
    - 셀 데이터가 너무 적은 테이블 제외 (non_empty < 4)
    - 중첩된 경우 더 작은 (안쪽) 테이블만 유지
    """
    page_area = page_width * page_height
    candidates = []
    for t in tables:
        bbox = list(t.bbox)
        area = (bbox[2] - bbox[0]) * (bbox[3] - bbox[1])
        if area > page_area * 0.85:
            continue
        try:
            rows = t.extract()
        except Exception:
            continue
        non_empty = sum(1 for row in rows for c in row if c and str(c).strip())
        if non_empty < 4:
            continue
        candidates.append((bbox, rows, area))

    filtered = []
    for i, (bbox_a, rows_a, area_a) in enumerate(candidates):
        contains_smaller = False
        for j, (bbox_b, _, area_b) in enumerate(candidates):
            if i == j:
                continue
            if area_b < area_a and _bbox_overlaps(bbox_b, bbox_a, 0.8):
                contains_smaller = True
                break
        if not contains_smaller:
            filtered.append((bbox_a, rows_a))
    return filtered


def _render_region_as_base64(page, bbox: list, zoom: float = 3.0) -> str:
    """PDF 페이지의 특정 영역을 PNG base64로 렌더링."""
    import base64
    rect = fitz.Rect(bbox)
    rect = fitz.Rect(rect.x0 - 4, rect.y0 - 4, rect.x1 + 4, rect.y1 + 4)
    matrix = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(clip=rect, matrix=matrix, alpha=False)
    png_bytes = pix.tobytes("png")
    return base64.b64encode(png_bytes).decode("ascii")


def _ocr_math_via_ai(image_b64: str) -> str:
    """AI 서버에 수식 이미지를 보내 LaTeX 변환 (동기 호출)."""
    url = f"{settings.SERVER_URL}/api/v1/evaluator/ocr-math"
    try:
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(url, json={"image_base64": image_b64})
            resp.raise_for_status()
            data = resp.json()
            return data.get("data", {}).get("latex", "") or ""
    except Exception as e:
        logger.error(f"수식 OCR 호출 실패: {e}")
        return ""


def _extract_text_with_pymupdf(file_path: str) -> str:
    """PyMuPDF로 폰트 크기 기반 heading 인식 + 다단 컬럼 처리하여 markdown 생성."""
    try:
        doc = fitz.open(file_path)
        # 1. 본문 폰트 크기 결정 (가장 빈도 높은 크기)
        size_counter: dict = {}
        for page in doc:
            data = page.get_text("dict")
            for block in data.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    for span in line.get("spans", []):
                        s = round(span["size"], 1)
                        size_counter[s] = size_counter.get(s, 0) + len(span.get("text", ""))
        if not size_counter:
            doc.close()
            return ""
        body_size = max(size_counter, key=size_counter.get)

        # 2. 페이지별 markdown 생성
        pages_md = []
        for page in doc:
            page_width = float(page.rect.width)
            page_height = float(page.rect.height)
            data = page.get_text("dict")

            # 표 감지 → markdown table 변환
            tables_md = []
            try:
                found_tables = page.find_tables()
                useful = _filter_useful_tables(found_tables.tables, page_width, page_height)
                for tbl_bbox, tbl_rows in useful:
                    tbl_md = _table_to_markdown(tbl_rows)
                    if tbl_md:
                        tables_md.append((tbl_bbox, tbl_md))
            except Exception as ex:
                logger.debug(f"표 감지 실패: {ex}")

            def _block_in_table(block):
                bbox = block.get("bbox", [0, 0, 0, 0])
                for tbl_bbox, _ in tables_md:
                    if _bbox_overlaps(bbox, tbl_bbox, 0.5):
                        return True
                return False

            blocks = [
                b for b in data.get("blocks", [])
                if b.get("type") == 0
                and not _is_sidebar_block(b, page_width, page_height)
                and not _block_in_table(b)
            ]
            blocks.sort(key=lambda b: (round(b["bbox"][1] / 10), b["bbox"][0]))

            md_parts = []
            tables_remaining = sorted(tables_md, key=lambda t: t[0][1])

            def _flush_tables_before(y_value: float):
                while tables_remaining and tables_remaining[0][0][1] < y_value:
                    md_parts.append(tables_remaining.pop(0)[1])

            for block in blocks:
                _flush_tables_before(block["bbox"][1])
                block_lines_md = []
                math_bbox = None
                for line in block.get("lines", []):
                    spans = line.get("spans", [])
                    if not spans:
                        continue
                    line_text = "".join(span.get("text", "") for span in spans).strip()
                    if not line_text:
                        continue
                    if line_text in ("…", "...", "···") or line_text.replace("…", "").replace(".", "").strip() == "":
                        continue

                    # 수식 라인 감지: 연속 라인의 bbox 누적
                    if _is_math_line(spans):
                        line_bbox = line.get("bbox", [0, 0, 0, 0])
                        if math_bbox is None:
                            math_bbox = list(line_bbox)
                        else:
                            math_bbox[0] = min(math_bbox[0], line_bbox[0])
                            math_bbox[1] = min(math_bbox[1], line_bbox[1])
                            math_bbox[2] = max(math_bbox[2], line_bbox[2])
                            math_bbox[3] = max(math_bbox[3], line_bbox[3])
                        continue
                    else:
                        if math_bbox is not None:
                            try:
                                img_b64 = _render_region_as_base64(page, math_bbox)
                                latex = _ocr_math_via_ai(img_b64)
                                block_lines_md.append(f"$${latex}$$" if latex.strip() else "$$\\text{[수식]}$$")
                            except Exception as ex:
                                logger.error(f"수식 OCR 실패: {ex}")
                                block_lines_md.append("$$\\text{[수식]}$$")
                            math_bbox = None

                    # heading level 결정
                    avg_size = sum(span["size"] for span in spans) / len(spans)
                    ratio = avg_size / body_size
                    if ratio >= 1.5:
                        block_lines_md.append(f"# {line_text}")
                    elif ratio >= 1.25:
                        block_lines_md.append(f"## {line_text}")
                    elif ratio >= 1.1:
                        block_lines_md.append(f"### {line_text}")
                    else:
                        block_lines_md.append(line_text)

                # 블록 끝 수식 처리
                if math_bbox is not None:
                    try:
                        img_b64 = _render_region_as_base64(page, math_bbox)
                        latex = _ocr_math_via_ai(img_b64)
                        block_lines_md.append(f"$${latex}$$" if latex.strip() else "$$\\text{[수식]}$$")
                    except Exception as ex:
                        logger.error(f"수식 OCR 실패: {ex}")
                        block_lines_md.append("$$\\text{[수식]}$$")

                # 같은 블록 내 라인 합치기 (연속 같은 level heading은 한 줄로)
                def _heading_level(line: str) -> int:
                    if line.startswith("# "): return 1
                    if line.startswith("## "): return 2
                    if line.startswith("### "): return 3
                    return 0

                def _is_math(line: str) -> bool:
                    return line.startswith("$$") and line.endswith("$$")

                def _strip_prefix(line: str, level: int) -> str:
                    return line[level + 1:] if level > 0 else line

                merged = []
                buffer_lines = []
                buffer_level = -1

                def _flush():
                    if not buffer_lines:
                        return
                    if buffer_level == 0:
                        merged.append(" ".join(buffer_lines))
                    else:
                        prefix = "#" * buffer_level + " "
                        merged.append(prefix + " ".join(buffer_lines))

                for line in block_lines_md:
                    if _is_math(line):
                        _flush()
                        buffer_lines = []
                        buffer_level = -1
                        merged.append(line)
                        continue
                    level = _heading_level(line)
                    content = _strip_prefix(line, level)
                    if level != buffer_level:
                        _flush()
                        buffer_lines = [content]
                        buffer_level = level
                    else:
                        buffer_lines.append(content)
                _flush()

                md_parts.append("\n\n".join(merged))

            for _, tbl_md in tables_remaining:
                md_parts.append(tbl_md)
            pages_md.append("\n\n".join(md_parts))

        doc.close()
        return "\n\n".join(pages_md)
    except Exception as e:
        logger.error(f"PyMuPDF 추출 실패: {e}")
        return ""


# ─── 진입점 ──────────────────────────────────────────────────

def process_pdf_sync(file_path: str) -> dict[str, Any]:
    """PDF → {text, total_pages, common_fonts, structure, has_text, summary}.

    1) LlamaParse 시도 → 실패 시 PyMuPDF fallback
    2) pdfplumber 로 폰트/마진/페이지 크기 메타데이터 보강
    """
    full_text = _extract_text_with_llamaparse(file_path)
    if not full_text:
        logger.info("[extraction] LlamaParse 사용 불가/실패 → PyMuPDF로 fallback")
        full_text = _extract_text_with_pymupdf(file_path)

    with pdfplumber.open(file_path) as pdf:
        all_fonts = set()
        page_layouts = []
        for page in pdf.pages:
            chars = page.chars
            if chars:
                char_x0 = min(c['x0'] for c in chars)
                char_top = min(c['top'] for c in chars)
                char_x1 = max(c['x1'] for c in chars)
                char_bottom = max(c['bottom'] for c in chars)
                margins = {
                    "top": round(float(char_top), 2),
                    "left": round(float(char_x0), 2),
                    "bottom": round(float(page.height - char_bottom), 2),
                    "right": round(float(page.width - char_x1), 2),
                }
                page_fonts = {f"{c['fontname']} ({round(c['size'], 1)}pt)" for c in chars if 'fontname' in c}
            else:
                margins = {"top": 0, "left": 0, "bottom": 0, "right": 0}
                page_fonts = set()
            all_fonts.update(page_fonts)
            page_layouts.append({
                "page_number": page.page_number,
                "width": float(page.width),
                "height": float(page.height),
                "margins": margins,
                "fonts": list(page_fonts),
            })
        return {
            "text": full_text.strip(),
            "summary": full_text.strip()[:200],
            "total_pages": len(pdf.pages),
            "common_fonts": list(all_fonts),
            "structure": page_layouts,
            "has_text": bool(full_text.strip()),
        }
