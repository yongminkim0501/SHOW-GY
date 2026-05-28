import asyncio
import html
import logging
import os
import pdfplumber
import fitz  # PyMuPDF
import httpx
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, update
from core.exceptions import InternalServerError
from core.config import settings
from models import Document, DocumentProfile
from sqlalchemy.orm.attributes import flag_modified
# 벡터화 및 저장 관련 서비스 임포트
from ..client.embedding_provider import TextProcessor, EmbeddingProvider
from ..repo.vector_repo import VectorRepository

logger = logging.getLogger(__name__)

# PyMuPDF span flags 비트 (PyMuPDF 문서 기준)
_FLAG_SUPERSCRIPT = 1 << 0
_FLAG_ITALIC = 1 << 1
_FLAG_SERIFED = 1 << 2
_FLAG_MONOSPACED = 1 << 3
_FLAG_BOLD = 1 << 4

# 정렬 추론 임계값
_ALIGN_LEFT_RATIO = 0.4
_ALIGN_RIGHT_RATIO = 0.6
_ALIGN_CENTER_LINE_WIDTH_RATIO = 0.7


def _extract_text_with_llamaparse(file_path: str) -> str:
    """LlamaParse API를 사용하여 PDF에서 markdown 추출.
    LLAMA_CLOUD_API_KEY 환경변수가 설정되어 있을 때만 동작.
    실패하면 빈 문자열 반환 → 호출부에서 PyMuPDF로 fallback.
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
            # premium_mode=True: 수식 LaTeX 변환 + 표/이미지 정확도 향상 (무료 plan에서도 가능)
            premium_mode=True,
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

# 서비스 객체 초기화
embedding_provider = EmbeddingProvider()
vector_repo = VectorRepository()

def _is_sidebar_block(block: dict, page_width: float, page_height: float) -> bool:
    """arxiv 사이드바처럼 페이지 가장자리에 세로로 쓰인 블록 감지."""
    bbox = block.get("bbox", [0, 0, 0, 0])
    x0, y0, x1, y1 = bbox
    width = x1 - x0
    height = y1 - y0
    # 매우 좁고 매우 길거나, 극단적으로 가장자리에 있으면 사이드바
    if width < page_width * 0.05 and height > page_height * 0.3:
        return True
    return False


# 수학 폰트 패턴 (LaTeX Computer Modern 등)
_MATH_FONT_PATTERNS = (
    "CMSY", "CMMI", "CMEX", "CMMIB", "CMBX",  # Computer Modern Math
    "MSAM", "MSBM",  # AMS symbols
    "SymbolMT", "Symbol",
    "STIX", "STIXMath",
    "MathJax",
    "ItalicMT",  # 일부 LaTeX 수식 italic
)


def _is_math_span(span: dict) -> bool:
    """span의 폰트가 수학 폰트인지 판별."""
    font = span.get("font", "")
    return any(pat in font for pat in _MATH_FONT_PATTERNS)


def _is_math_line(spans: list) -> bool:
    """라인의 spans 중 수학 폰트가 다수면 수식 라인으로 간주.
    - 수학 폰트가 60% 이상이고
    - 일반 텍스트 길이(영문 단어)가 매우 적어야 함 (저자명/영어 본문 제외)
    """
    if not spans:
        return False
    math_count = sum(1 for s in spans if _is_math_span(s))
    if math_count < len(spans) * 0.6:
        return False
    # 수학 폰트가 아닌 span의 텍스트를 합쳐서 일반 단어 길이 체크
    non_math_text = "".join(
        s.get("text", "") for s in spans if not _is_math_span(s)
    ).strip()
    # 영문/한글 단어가 30자 이상이면 본문으로 간주 (저자명 등)
    if len(non_math_text) > 30:
        return False
    return True


def _table_to_markdown(rows: list) -> str:
    """2D 리스트(셀 데이터)를 markdown table 문자열로 변환."""
    # None을 빈 문자열로 정리하고 빈 행 제거
    cleaned = []
    for row in rows:
        normalized = [(c or "").replace("\n", " ").strip() for c in row]
        if any(normalized):
            cleaned.append(normalized)

    if not cleaned:
        return ""

    # 모든 행의 컬럼 수를 일치시키기
    max_cols = max(len(row) for row in cleaned)
    cleaned = [row + [""] * (max_cols - len(row)) for row in cleaned]

    if max_cols == 0:
        return ""

    # 한 셀짜리 표는 markdown table보다 일반 텍스트가 자연스러움
    if max_cols == 1:
        return "\n".join(row[0] for row in cleaned if row[0])

    # 첫 행을 헤더로 사용
    header = cleaned[0]
    separator = ["---"] * max_cols
    body = cleaned[1:] if len(cleaned) > 1 else []

    md_lines = ["| " + " | ".join(header) + " |"]
    md_lines.append("| " + " | ".join(separator) + " |")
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
    """의미 있는 표만 골라내기:
    - 페이지의 80% 이상을 차지하는 wrapper 테이블 제외
    - 셀 데이터가 너무 적은 테이블 제외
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

    # 큰 테이블이 작은 테이블을 포함하면 큰 것 제외 (작은 sub-table 우선)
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
    """PDF 페이지의 특정 영역을 PNG base64로 렌더링 (data URL 없이 순수 base64)."""
    import base64
    rect = fitz.Rect(bbox)
    # 약간 padding 추가
    rect = fitz.Rect(rect.x0 - 4, rect.y0 - 4, rect.x1 + 4, rect.y1 + 4)
    matrix = fitz.Matrix(zoom, zoom)  # 고해상도
    pix = page.get_pixmap(clip=rect, matrix=matrix, alpha=False)
    png_bytes = pix.tobytes("png")
    return base64.b64encode(png_bytes).decode("ascii")


def _ocr_math_via_ai(image_b64: str) -> str:
    """AI 서버에 수식 이미지를 보내 LaTeX로 변환받기 (동기 호출)."""
    import httpx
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

        # 1. 전체 문서에서 본문 폰트 크기 결정 (가장 빈도 높은 크기)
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
            tables_md = []  # [(bbox, md_string), ...]
            try:
                found_tables = page.find_tables()
                useful = _filter_useful_tables(found_tables.tables, page_width, page_height)
                for tbl_bbox, tbl_rows in useful:
                    tbl_md = _table_to_markdown(tbl_rows)
                    if tbl_md:
                        tables_md.append((tbl_bbox, tbl_md))
            except Exception as ex:
                logger.debug(f"표 감지 실패: {ex}")

            # 사이드바 제거 + 표 영역에 속한 블록 제거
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
            # 위→아래 정렬
            blocks.sort(key=lambda b: (round(b["bbox"][1] / 10), b["bbox"][0]))

            md_parts = []
            # 표를 위치 순서에 맞게 끼워넣기 위한 큐 (y 좌표 순)
            tables_remaining = sorted(tables_md, key=lambda t: t[0][1])

            def _flush_tables_before(y_value: float):
                """주어진 y 좌표 이전의 모든 테이블을 md_parts에 삽입."""
                while tables_remaining and tables_remaining[0][0][1] < y_value:
                    md_parts.append(tables_remaining.pop(0)[1])

            for block in blocks:
                _flush_tables_before(block["bbox"][1])
                # 블록 내 모든 line을 순회
                block_lines_md = []
                math_bbox = None  # 연속된 수식 라인의 bbox 누적
                for line in block.get("lines", []):
                    spans = line.get("spans", [])
                    if not spans:
                        continue

                    line_text = "".join(span.get("text", "") for span in spans).strip()
                    if not line_text:
                        continue

                    # 의미 없는 라인 (말줄임표, 빈 점 등) 스킵
                    if line_text in ("…", "...", "···") or line_text.replace("…", "").replace(".", "").strip() == "":
                        continue

                    # 수식 라인 감지: 연속된 수식 라인의 bbox 누적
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
                        # 수식 블록 종료 → 이미지 렌더링 후 AI OCR로 LaTeX 변환
                        if math_bbox is not None:
                            try:
                                img_b64 = _render_region_as_base64(page, math_bbox)
                                latex = _ocr_math_via_ai(img_b64)
                                if latex.strip():
                                    block_lines_md.append(f"$${latex}$$")
                                else:
                                    block_lines_md.append("$$\\text{[수식]}$$")
                            except Exception as ex:
                                logger.error(f"수식 OCR 실패: {ex}")
                                block_lines_md.append("$$\\text{[수식]}$$")
                            math_bbox = None

                    # 한 줄의 평균 폰트 크기로 heading level 결정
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

                # 블록 끝에 남은 수식 처리
                if math_bbox is not None:
                    try:
                        img_b64 = _render_region_as_base64(page, math_bbox)
                        latex = _ocr_math_via_ai(img_b64)
                        if latex.strip():
                            block_lines_md.append(f"$${latex}$$")
                        else:
                            block_lines_md.append("$$\\text{[수식]}$$")
                    except Exception as ex:
                        logger.error(f"수식 OCR 실패: {ex}")
                        block_lines_md.append("$$\\text{[수식]}$$")

                # 같은 블록 내 라인 합치기:
                # - 연속된 같은 레벨의 heading은 한 줄로 합침
                # - 본문 라인들도 공백으로 합침 (문장 연결)
                # - 수식 블록($$)은 단독으로 유지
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
                buffer_level = -1  # -1 = 비어있음, 0 = 본문, 1~3 = heading 레벨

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

            # 페이지 끝에 남은 표 모두 flush
            for _, tbl_md in tables_remaining:
                md_parts.append(tbl_md)

            pages_md.append("\n\n".join(md_parts))

        doc.close()
        return "\n\n".join(pages_md)
    except Exception as e:
        logger.error(f"PyMuPDF 추출 실패: {e}")
        return ""


# [내부 함수] 기존 PDF 추출 로직
def _process_pdf_sync(file_path: str):
    # 텍스트 추출: LlamaParse 우선, 실패 시 PyMuPDF로 fallback
    full_text = _extract_text_with_llamaparse(file_path)
    if not full_text:
        logger.info("[extraction] LlamaParse 사용 불가/실패 → PyMuPDF로 fallback")
        full_text = _extract_text_with_pymupdf(file_path)

    # 폰트/마진/페이지 크기는 pdfplumber로 추출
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
                    "right": round(float(page.width - char_x1), 2)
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
                "fonts": list(page_fonts)
            })

        return {
            "text": full_text.strip(),
            "summary": full_text.strip()[:200],
            "total_pages": len(pdf.pages),
            "common_fonts": list(all_fonts),
            "structure": page_layouts,
            "has_text": bool(full_text.strip())
        }


# ───────────────────────────────────────────────────────────────────────────
# [신규] PDF → 비주얼 충실도 HTML 추출 파이프라인 (Phase 1+2+3)
# 설계: docs/superpowers/specs/2026-05-06-pdf-visual-fidelity-design.md
#
# 기존 _process_pdf_sync(LlamaParse)는 그대로 유지하고, 이 함수는 병렬로 실행되어
# 시각 정보(표 컬럼 너비, 굵기/기울임/색상, 정렬)를 보존한 HTML을 생성한다.
# 실패 시 빈 dict 반환 → frontend가 기존 markdown 경로로 자동 fallback.
# ───────────────────────────────────────────────────────────────────────────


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
    """라인 bbox의 X중심 vs 페이지 너비로 left/center/right 추론.
    설계 임계값: spec 문서 Phase 3 참고."""
    if not line_bbox or page_width <= 0:
        return "left"
    x0, _, x1, _ = line_bbox
    line_center = (x0 + x1) / 2
    line_width = x1 - x0
    center_ratio = line_center / page_width

    # 중앙 정렬: 중심이 가운데이고 라인이 페이지를 가득 채우지 않을 때
    if (
        _ALIGN_LEFT_RATIO <= center_ratio <= _ALIGN_RIGHT_RATIO
        and line_width < page_width * _ALIGN_CENTER_LINE_WIDTH_RATIO
    ):
        return "center"
    # 우측 정렬: 라인 끝이 페이지 우측에 붙어있고 좌측 여백이 큼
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
    키는 (bold, italic, color)로만 구분 (font/size 차이는 무시 — Phase 4 영역)."""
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
    """PyMuPDF line dict → <p style="text-align:..."> HTML.
    같은 스타일 인접 span 병합 후 wrap."""
    spans = line.get("spans") or []
    if not spans:
        return ""

    # 같은 스타일 인접 span 텍스트 병합
    merged: list[tuple[tuple, str]] = []  # [(style_key, text)]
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
    """pdfplumber 표 cells (list[list[str|None]]) + 컬럼 비율(%) → HTML <table>.
    table-layout: fixed + colgroup width로 컬럼 비율 잠금."""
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
    """GFM 표 개수 추정 — 구분선(|---|---|) 라인을 카운트.
    visual_html 품질 게이트용: pdfplumber가 표를 못 잡으면 markdown fallback 시켜야 함."""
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
        # 모든 셀이 -, :, 공백으로만 구성되어 있으면 구분선
        if cells and all(set(c.strip()) <= set("-:") for c in cells if c.strip()):
            count += 1
    return count


def _extract_table_regions(file_path: str) -> dict[int, list[dict]]:
    """pdfplumber로 페이지별 표 영역 추출. Returns: {page_num: [{bbox, cells, col_widths_pct}, ...]}"""
    out: dict[int, list[dict]] = {}
    try:
        with pdfplumber.open(file_path) as pdf:
            for page_idx, page in enumerate(pdf.pages):
                page_tables = []
                for table in page.find_tables():
                    bbox = table.bbox  # (x0, y0, x1, y1)
                    cells = table.extract() or []
                    # table.columns: 컬럼 경계 x좌표 리스트 (n+1개)
                    cols = list(getattr(table, "columns", None) or [])
                    col_widths_pct: list[float] = []
                    if cols and len(cols) >= 2:
                        total = cols[-1] - cols[0]
                        if total > 0:
                            for i in range(len(cols) - 1):
                                col_widths_pct.append((cols[i + 1] - cols[i]) / total * 100)
                    # columns 정보 못 받았으면 셀 개수로 균등 분배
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


def _process_pdf_visual_sync(file_path: str, markdown_text: str = "") -> dict:
    """PDF → 시각 충실도 HTML. 실패 시 {} 반환 → frontend가 markdown fallback.

    Phase 1: 표 컬럼 너비 (pdfplumber + table-layout: fixed + colgroup)
    Phase 2: 굵기/기울임/색상 (PyMuPDF span flags + color)
    Phase 3: 정렬 (bbox X 분석)

    Args:
        file_path: PDF 경로
        markdown_text: LlamaParse markdown 결과 (품질 게이트용 reference)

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

            # 페이지의 텍스트 블록 (PyMuPDF dict)
            page_dict = page.get_text("dict")
            blocks = page_dict.get("blocks", []) or []

            # 표 출력 추적: 같은 표를 두 번 안 그리도록
            tables_emitted: set[int] = set()

            for block in blocks:
                if block.get("type") != 0:  # 0 = text, 1 = image
                    continue
                block_bbox = block.get("bbox")

                # 이 블록이 어느 표 영역과 겹치는지
                covering_table_idx = None
                for ti, tbb in enumerate(page_table_bboxes):
                    if _bbox_overlaps(block_bbox, tbb):
                        covering_table_idx = ti
                        break

                if covering_table_idx is not None:
                    # 표 영역 내 텍스트 블록은 일반 단락으로 안 그리고,
                    # 첫 진입 시점에 표 전체를 한 번만 출력.
                    if covering_table_idx not in tables_emitted:
                        tinfo = page_tables[covering_table_idx]
                        html_parts.append(_table_to_html(tinfo["cells"], tinfo["col_widths_pct"]))
                        tables_emitted.add(covering_table_idx)
                    continue

                # 일반 텍스트 블록 → 라인별 <p>
                for line in block.get("lines", []) or []:
                    line_html = _line_to_html(line, page_width)
                    if line_html:
                        html_parts.append(line_html)

            # 페이지에서 텍스트 블록이 표 영역과 안 겹친 표(드물지만 안전망)
            for ti, tinfo in enumerate(page_tables):
                if ti not in tables_emitted:
                    html_parts.append(_table_to_html(tinfo["cells"], tinfo["col_widths_pct"]))
                    tables_emitted.add(ti)

        doc.close()
        result_html = "\n".join(html_parts)

        # 품질 게이트: markdown엔 표가 있는데 우리는 못 잡았으면 무효화
        # (pdfplumber가 명시적 grid 없는 표를 놓치는 케이스가 흔함 — 이때 셀이 단락으로 흩어짐)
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
        # 실패해도 기존 흐름은 영향 없음 (frontend fallback)
        logger.warning(f"[visual] _process_pdf_visual_sync 실패 — markdown fallback: {e}")
        return {}


# [메인 함수] 비동기 파이프라인 수정
async def run_extraction_pipeline(db: AsyncSession, doc_id: int):
    # 1. 문서 조회 (비동기)
    stmt = select(Document).where(Document.id == doc_id)
    result = await db.execute(stmt)
    doc = result.scalars().first()

    if not doc:
        logger.error(f"[Error] Document {doc_id} not found")
        return

    try:
        # 2. PDF 처리 (비동기 스레드 실행) — 기존 LlamaParse markdown 파이프라인
        extraction_result = await asyncio.to_thread(_process_pdf_sync, doc.file_path)

        # 2-b. [DISABLED 2026-05-06] 시각 충실도 HTML 파이프라인
        # spec: docs/superpowers/specs/2026-05-06-pdf-visual-fidelity-design.md
        # 사유: pdfplumber 표 검출률이 낮은 PDF에서 깨짐 + LlamaParse markdown 렌더가 이미 양호.
        # 함수 정의(_process_pdf_visual_sync 외)는 남겨두어 추후 재활성화 가능.
        # 다시 켜려면 아래 try 블록 주석 해제.
        #
        # try:
        #     visual_result = await asyncio.to_thread(
        #         _process_pdf_visual_sync,
        #         doc.file_path,
        #         extraction_result.get("text", "") or "",
        #     )
        #     if visual_result.get("visual_html"):
        #         extraction_result["visual_html"] = visual_result["visual_html"]
        # except Exception as visual_err:
        #     logger.warning(f"[visual] 추가 추출 실패 (markdown으로 fallback) doc_id={doc_id}: {visual_err}")

        # 3. RDB 먼저 업데이트 (성공 상태 확정)
        doc.extracted_data = extraction_result
        doc.status = "completed" if extraction_result["has_text"] else "ocr_process"
        await db.commit()

        # 4. RDB 커밋 후 Vector DB 저장 (실패 시 rollback 대상 없음)
        if extraction_result.get("has_text"):
            try:
                full_text = extraction_result["text"]
                chunks = TextProcessor.split_text(full_text)
                embeddings = await asyncio.to_thread(
                    embedding_provider.get_embeddings, chunks
                )
                await vector_repo.add_documents(doc_id, embeddings, chunks)
            except Exception as vec_err:
                # Vector DB 실패는 status 별도 표시, RDB는 그대로 유지
                logger.error(f"[Vector DB 저장 실패] doc_id={doc_id}: {vec_err}")
                stmt = update(Document).where(Document.id == doc_id).values(status="vector_failed")
                await db.execute(stmt)
                await db.commit()

        # 5. Document Profile 생성 (AI 서버 호출)
        if extraction_result.get("has_text"):
            try:
                await _build_and_save_profile(db, doc_id, extraction_result["text"])
            except Exception as profile_err:
                # 프로파일 실패는 추출 자체와는 분리해서 상태 표기 (재시도 가능 신호)
                logger.error(f"[Profile 생성 실패] doc_id={doc_id}: {profile_err}")
                try:
                    await db.rollback()
                    stmt = (
                        update(Document)
                        .where(Document.id == doc_id)
                        .values(status="profile_failed")
                    )
                    await db.execute(stmt)
                    await db.commit()
                except Exception as status_err:
                    await db.rollback()
                    logger.error(
                        f"[Profile 상태 업데이트 실패] doc_id={doc_id}: {status_err}"
                    )

    except Exception as e:
        await db.rollback()
        # detached 객체 수정 대신 별도 쿼리로 status 업데이트
        try:
            stmt = update(Document).where(Document.id == doc_id).values(status="failed")
            await db.execute(stmt)
            await db.commit()
        except Exception:
            await db.rollback()
        raise InternalServerError(detail=f"Extraction Error for doc_id {doc_id}: {str(e)}")


async def _build_and_save_profile(db: AsyncSession, doc_id: int, text: str):
    """AI 서버에 profile 생성 요청 후 DocumentProfile 테이블에 저장."""
    ai_url = f"{settings.SERVER_URL}/api/v1/evaluator/build-profile"

    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(ai_url, json={"text": text})
        resp.raise_for_status()

    result = resp.json()
    profile_data = result.get("data")
    if not profile_data:
        raise ValueError("AI 서버에서 빈 프로파일 반환")

    version = profile_data.get("version")

    # upsert
    stmt = select(DocumentProfile).where(DocumentProfile.document_id == doc_id)
    existing = (await db.execute(stmt)).scalars().first()

    if existing:
        existing.profile_data = profile_data
        existing.version = version
        flag_modified(existing, "profile_data")
    else:
        db.add(DocumentProfile(
            document_id=doc_id,
            profile_data=profile_data,
            version=version,
        ))

    await db.commit()
    logger.info(f"[Profile 저장 완료] doc_id={doc_id}, version={version}")