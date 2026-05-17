"""
승인자 선호도(ApproverPreference) 누적/병합 로직.

문서가 승인될 때마다:
1. extracted_data에서 시각 정보(여백, 폰트, 페이지 크기) 누적
2. DocumentProfile.profile_data에서 텍스트 스타일(톤, 어휘, 형식, 구조) 누적
"""
from collections import Counter
from typing import Any, Optional


# ---------------------------------------------------------------------------
# 폰트 정규화 — PDF에서 추출된 raw 폰트 이름을 Quill 등록 키로 변환
# Quill 등록 키 (frontend/setupQuill.ts와 fonts.ts 참조):
#   sans-serif, serif, monospace,
#   YeogiOttaeJalnan, OngleipParkDahyeon, KerisKeduLine, Yeongwol,
#   Hamchorom, Simple, DaeguDongseongRo, GiantsInline, Mujeokhaebeong,
#   Cafe24Decobox, NanumGothic, NanumMyeongjo, JejuGothic, BlackHanSans
# ---------------------------------------------------------------------------

# 부분 매칭용 매핑 — key는 모두 lowercase, 공백 제거
_FONT_MAPPING_RULES = [
    # 한글 sans-serif 계열
    ("nanumgothic", "NanumGothic"),
    ("nanum gothic", "NanumGothic"),
    ("notosans", "NanumGothic"),
    ("notosanscjk", "NanumGothic"),
    ("notosanskr", "NanumGothic"),
    ("malgun", "NanumGothic"),
    ("맑은고딕", "NanumGothic"),
    ("dotum", "NanumGothic"),
    ("돋움", "NanumGothic"),
    ("gulim", "NanumGothic"),
    ("굴림", "NanumGothic"),
    ("applegothic", "NanumGothic"),
    # 한글 serif 계열
    ("nanummyeongjo", "NanumMyeongjo"),
    ("nanum myeongjo", "NanumMyeongjo"),
    ("notoserif", "NanumMyeongjo"),
    ("batang", "NanumMyeongjo"),
    ("바탕", "NanumMyeongjo"),
    ("hamchorom", "Hamchorom"),
    ("함초롬", "Hamchorom"),
    # 영문 sans-serif → 시스템 sans
    ("arial", "sans-serif"),
    ("helvetica", "sans-serif"),
    ("verdana", "sans-serif"),
    ("tahoma", "sans-serif"),
    ("calibri", "sans-serif"),
    # 영문 serif → 한글 명조 (한글 본문이 더 흔함)
    ("timesnewroman", "NanumMyeongjo"),
    ("times new roman", "NanumMyeongjo"),
    ("georgia", "NanumMyeongjo"),
    ("garamond", "NanumMyeongjo"),
    # monospace
    ("courier", "monospace"),
    ("consolas", "monospace"),
    ("monaco", "monospace"),
    # 데코 한글 (Quill 키와 거의 일치)
    ("yeogiottaejalnan", "YeogiOttaeJalnan"),
    ("ongleipparkdahyeon", "OngleipParkDahyeon"),
    ("keriskeduline", "KerisKeduLine"),
    ("yeongwol", "Yeongwol"),
    ("simple", "Simple"),
    ("daegudongseongro", "DaeguDongseongRo"),
    ("giantsinline", "GiantsInline"),
    ("mujeokhaebeong", "Mujeokhaebeong"),
    ("cafe24decobox", "Cafe24Decobox"),
    ("jejugothic", "JejuGothic"),
    ("blackhansans", "BlackHanSans"),
]


def normalize_font_to_quill_key(raw: Optional[str]) -> str:
    """PDF 추출 폰트 이름 → Quill 등록 키.
    매칭 실패 시 'sans-serif' fallback.
    """
    if not raw or not isinstance(raw, str):
        return "sans-serif"
    norm = raw.lower().replace(" ", "").replace("-", "").replace("_", "")
    for needle, qkey in _FONT_MAPPING_RULES:
        needle_norm = needle.replace(" ", "").replace("-", "").replace("_", "")
        if needle_norm in norm:
            return qkey
    return "sans-serif"


# ---------------------------------------------------------------------------
# 메인 진입점
# ---------------------------------------------------------------------------


def merge_accumulated_data(
    existing: Optional[dict],
    new_extracted: Optional[dict],
    new_profile_data: Optional[dict] = None,
) -> dict:
    """승인자 누적 데이터에 새 문서의 스타일 정보를 병합.

    Args:
        existing: 기존 ApproverPreference.accumulated_data (없으면 None)
        new_extracted: 새로 승인된 문서의 extracted_data
                       (structure, common_fonts, total_pages 포함)
        new_profile_data: 새로 승인된 문서의 DocumentProfile.profile_data
                          (structure, tone, lexical, format, punctuation 포함)

    Returns:
        병합된 누적 데이터 — 시각 + 텍스트 스타일 통합.
    """
    existing = existing if isinstance(existing, dict) else _empty_accumulated()

    # ─── 1. 시각 스타일 (extracted_data 기반) ──────────────────────
    if new_extracted:
        new_margins = _extract_margins(new_extracted.get("structure") or [])
        new_fonts = _extract_fonts(new_extracted)
        new_page_sizes = _extract_page_sizes(new_extracted.get("structure") or [])
        new_page_count = len(new_extracted.get("structure") or [])
    else:
        new_margins = []
        new_fonts = Counter()
        new_page_sizes = Counter()
        new_page_count = 0

    prev_count = existing.get("approved_document_count", 0)
    prev_pages = existing.get("total_pages_analyzed", 0)
    prev_avg_margins = existing.get("avg_margins") or {
        "top": 0, "left": 0, "bottom": 0, "right": 0
    }
    prev_top_fonts = existing.get("top_fonts") or []
    prev_page_sizes = existing.get("common_page_sizes") or []

    merged_margins = _merge_margins(prev_avg_margins, prev_pages, new_margins, new_page_count)
    merged_fonts = _merge_font_counts(prev_top_fonts, new_fonts)
    merged_sizes = _merge_page_sizes(prev_page_sizes, new_page_sizes)

    # ─── 2. 텍스트 스타일 (DocumentProfile.profile_data 기반) ─────
    merged_text_style = _merge_text_style(
        existing.get("text_style") or {},
        new_profile_data,
        prev_count,  # 기존 문서 수 (가중평균용)
    )

    return {
        "avg_margins": merged_margins,
        "top_fonts": merged_fonts,
        "common_page_sizes": merged_sizes,
        "total_pages_analyzed": prev_pages + new_page_count,
        "approved_document_count": prev_count + 1,
        "text_style": merged_text_style,
    }


def format_style_profile(accumulated: Optional[dict]) -> str:
    """누적 데이터를 AI 서버에 전달할 자연어 스타일 가이드로 변환.
    챗봇 LLM 프롬프트에 직접 주입되므로 구조화된 한국어로 작성한다.
    """
    if not accumulated:
        return ""

    sections: list[str] = ["다음은 해당 문서 승인자(팀장)가 선호하는 문서 스타일입니다."]

    # ── [텍스트 스타일] ─────────────────────────────────────────
    text_style = accumulated.get("text_style") or {}
    text_lines: list[str] = []

    tone_dist = text_style.get("tone_distribution")
    dominant_tone = text_style.get("dominant_tone")
    if dominant_tone and dominant_tone != "unknown" and tone_dist:
        ratio = tone_dist.get(dominant_tone, 0)
        text_lines.append(
            f"- 어조: {dominant_tone} 중심 ({int(ratio * 100)}%)"
        )
    politeness = text_style.get("politeness_level")
    if politeness and politeness != "unknown":
        ko = {"high": "높음", "mid": "보통", "low": "낮음", "neutral": "중립"}.get(politeness, politeness)
        text_lines.append(f"- 공손도: {ko}")

    connectives = text_style.get("top_connectives") or []
    if connectives:
        text_lines.append(f"- 자주 사용하는 연결어: {', '.join(connectives[:6])}")

    modality = text_style.get("modality_level")
    if modality and modality != "unknown":
        ko = {"high": "강함 (~합니다, ~겠습니다)", "medium": "중간 (~할 수 있습니다)", "low": "약함 (~한다, ~다)"}.get(modality, modality)
        text_lines.append(f"- 완곡 표현 수준: {ko}")

    date_fmt = text_style.get("preferred_date_format")
    if date_fmt:
        text_lines.append(f"- 날짜 형식: {date_fmt}")

    list_fmt = text_style.get("preferred_list_format")
    if list_fmt:
        ko = {
            "number_dot": "1. 형식 (번호+마침표)",
            "number_paren": "1) 형식 (번호+괄호)",
            "dash": "- 형식 (대시)",
            "asterisk": "* 형식 (별표)",
            "bullet": "• 형식 (글머리)",
        }.get(list_fmt, list_fmt)
        text_lines.append(f"- 리스트 형식: {ko}")

    quote_fmt = text_style.get("preferred_quote_format")
    if quote_fmt:
        ko = {"curly_quotes": "곡선 따옴표 (\u201c \u201d)", "ascii_quotes": "직선 따옴표 (\" \")"}.get(quote_fmt, quote_fmt)
        text_lines.append(f"- 인용 부호: {ko}")

    if text_lines:
        sections.append("[텍스트 스타일]\n" + "\n".join(text_lines))

    # ── [구조 스타일] ─────────────────────────────────────────
    struct_lines: list[str] = []
    avg_para = text_style.get("avg_paragraph_lines")
    if avg_para:
        struct_lines.append(f"- 단락당 평균 {avg_para:.1f}줄")
    bullet_ratio = text_style.get("bullet_ratio")
    numbered_ratio = text_style.get("numbered_ratio")
    if numbered_ratio is not None or bullet_ratio is not None:
        parts = []
        if numbered_ratio is not None:
            parts.append(f"번호 매김 {int(numbered_ratio * 100)}%")
        if bullet_ratio is not None:
            parts.append(f"글머리 기호 {int(bullet_ratio * 100)}%")
        if parts:
            struct_lines.append(f"- 리스트 사용: {', '.join(parts)}")
    if struct_lines:
        sections.append("[구조 스타일]\n" + "\n".join(struct_lines))

    # ── [시각 스타일] ─────────────────────────────────────────
    visual_lines: list[str] = []
    margins = accumulated.get("avg_margins")
    if margins and any(margins.get(k) for k in ("top", "left", "bottom", "right")):
        visual_lines.append(
            f"- 평균 여백: 위 {margins.get('top', 0):.0f}px, "
            f"좌 {margins.get('left', 0):.0f}px, "
            f"아래 {margins.get('bottom', 0):.0f}px, "
            f"우 {margins.get('right', 0):.0f}px"
        )

    top_fonts = accumulated.get("top_fonts") or []
    if top_fonts:
        top3 = ", ".join(f["name"] for f in top_fonts[:3])
        visual_lines.append(f"- 자주 사용하는 폰트: {top3}")

    sizes = accumulated.get("common_page_sizes") or []
    if sizes:
        main = sizes[0]
        visual_lines.append(
            f"- 주요 페이지 크기: {main.get('width', 0):.0f} x {main.get('height', 0):.0f}"
        )
    if visual_lines:
        sections.append("[시각 스타일 — PDF 내보내기 시 자동 적용]\n" + "\n".join(visual_lines))

    # ── 메타 ────────────────────────────────────────────────
    count = accumulated.get("approved_document_count", 0)
    if count:
        sections.append(f"(총 {count}건의 승인 문서 기반 누적 통계)")

    sections.append("위 스타일을 최대한 준수하여 문서를 편집해주세요.")
    return "\n\n".join(sections)


# ---------------------------------------------------------------------------
# 내부 함수 — 시각 정보 (기존 유지)
# ---------------------------------------------------------------------------


def _empty_accumulated() -> dict:
    return {
        "avg_margins": {"top": 0, "left": 0, "bottom": 0, "right": 0},
        "top_fonts": [],
        "common_page_sizes": [],
        "total_pages_analyzed": 0,
        "approved_document_count": 0,
        "text_style": {},
    }


def _extract_margins(structure: list) -> list[dict]:
    margins = []
    for page in structure:
        if isinstance(page, dict) and isinstance(page.get("margins"), dict):
            margins.append(page["margins"])
    return margins


def _extract_fonts(extracted: dict) -> Counter:
    """extracted_data에서 폰트 빈도 추출 + Quill 키로 정규화."""
    counter: Counter = Counter()
    for page in extracted.get("structure") or []:
        if isinstance(page, dict):
            for font in page.get("fonts") or []:
                quill_key = normalize_font_to_quill_key(font)
                counter[quill_key] += 1
    if not counter:
        for font in extracted.get("common_fonts") or []:
            quill_key = normalize_font_to_quill_key(font)
            counter[quill_key] += 1
    return counter


def _extract_page_sizes(structure: list) -> Counter:
    counter: Counter = Counter()
    for page in structure:
        if not isinstance(page, dict):
            continue
        w = page.get("width")
        h = page.get("height")
        if w is not None and h is not None:
            counter[(round(float(w), 1), round(float(h), 1))] += 1
    return counter


def _merge_margins(
    prev_avg: dict, prev_pages: int, new_margins_list: list[dict], new_pages: int,
) -> dict:
    if not new_margins_list:
        return prev_avg
    new_avg = {"top": 0.0, "left": 0.0, "bottom": 0.0, "right": 0.0}
    for m in new_margins_list:
        for key in new_avg:
            new_avg[key] += float(m.get(key, 0) or 0)
    for key in new_avg:
        new_avg[key] /= len(new_margins_list)
    total = prev_pages + new_pages
    if total == 0:
        return new_avg
    merged = {}
    for key in ("top", "left", "bottom", "right"):
        merged[key] = round(
            (float(prev_avg.get(key, 0) or 0) * prev_pages + new_avg[key] * new_pages) / total,
            2,
        )
    return merged


def _merge_font_counts(prev_top_fonts: list[dict], new_counter: Counter) -> list[dict]:
    merged: Counter = Counter()
    for item in prev_top_fonts:
        if isinstance(item, dict) and item.get("name"):
            merged[item["name"]] += int(item.get("count", 0))
    for name, cnt in new_counter.items():
        merged[name] += cnt
    return [{"name": name, "count": cnt} for name, cnt in merged.most_common(10)]


def _merge_page_sizes(prev_sizes: list[dict], new_counter: Counter) -> list[dict]:
    merged: Counter = Counter()
    for item in prev_sizes:
        if isinstance(item, dict):
            key = (
                round(float(item.get("width", 0) or 0), 1),
                round(float(item.get("height", 0) or 0), 1),
            )
            merged[key] += int(item.get("count", 0))
    for key, cnt in new_counter.items():
        merged[key] += cnt
    return [
        {"width": w, "height": h, "count": c}
        for (w, h), c in merged.most_common(5)
    ]


# ---------------------------------------------------------------------------
# 내부 함수 — 텍스트 스타일 (DocumentProfile.profile_data 기반, 신규)
# ---------------------------------------------------------------------------


def _merge_text_style(
    prev: dict,
    new_profile: Optional[dict],
    prev_doc_count: int,
) -> dict:
    """DocumentProfile.profile_data를 누적.
    가중평균 (prev_doc_count : 1) 으로 비율 키 병합.
    """
    if not new_profile:
        return prev or {}

    prev = prev if isinstance(prev, dict) else {}
    n = prev_doc_count
    weight_prev = n / (n + 1) if (n + 1) > 0 else 0
    weight_new = 1 / (n + 1) if (n + 1) > 0 else 1

    # ── tone ────────────────────────────────────────────
    new_tone = (new_profile.get("tone") or {}) if isinstance(new_profile.get("tone"), dict) else {}
    prev_dist = prev.get("tone_distribution") or {}
    new_dist = new_tone.get("ending_ratios") or {}

    merged_dist: dict = {}
    all_keys = set(prev_dist.keys()) | set(new_dist.keys())
    for k in all_keys:
        merged_dist[k] = round(
            (float(prev_dist.get(k, 0)) * weight_prev) + (float(new_dist.get(k, 0)) * weight_new),
            4,
        )
    # dominant_tone은 'unknown'을 제외하고 가장 큰 비율의 실제 어조를 선택
    # (영어/혼합 문서가 많아 unknown이 1위가 되는 경우 대비)
    real_tones = {k: v for k, v in merged_dist.items() if k and k != "unknown" and v > 0}
    if real_tones:
        dominant_tone = max(real_tones.items(), key=lambda x: x[1])[0]
    elif merged_dist:
        dominant_tone = max(merged_dist.items(), key=lambda x: x[1])[0]
    else:
        dominant_tone = None

    # 공손도는 모드 (가장 자주 등장한 값)
    prev_polite_counter = prev.get("_politeness_counter") or {}
    new_polite = new_tone.get("politeness")
    polite_counter = dict(prev_polite_counter)
    if new_polite:
        polite_counter[new_polite] = polite_counter.get(new_polite, 0) + 1
    politeness_level = (
        max(polite_counter.items(), key=lambda x: x[1])[0]
        if polite_counter else None
    )

    # ── lexical ─────────────────────────────────────────
    new_lex = (new_profile.get("lexical") or {}) if isinstance(new_profile.get("lexical"), dict) else {}
    prev_conn_counter = prev.get("_connectives_counter") or {}
    conn_counter = dict(prev_conn_counter)
    for c in (new_lex.get("connectives") or []):
        conn_counter[c] = conn_counter.get(c, 0) + 1
    top_connectives = [
        k for k, _ in sorted(conn_counter.items(), key=lambda x: -x[1])[:10]
    ]

    prev_modality_counter = prev.get("_modality_counter") or {}
    modality_counter = dict(prev_modality_counter)
    new_modality = new_lex.get("modality")
    if new_modality:
        modality_counter[new_modality] = modality_counter.get(new_modality, 0) + 1
    modality_level = (
        max(modality_counter.items(), key=lambda x: x[1])[0]
        if modality_counter else None
    )

    # ── format ──────────────────────────────────────────
    new_fmt = (new_profile.get("format") or {}) if isinstance(new_profile.get("format"), dict) else {}

    def _mode_from_list(prev_counter_key: str, new_values: list, ko_label: str = "") -> tuple[dict, Optional[str]]:
        prev_c = prev.get(prev_counter_key) or {}
        c = dict(prev_c)
        for v in (new_values or []):
            c[v] = c.get(v, 0) + 1
        mode = max(c.items(), key=lambda x: x[1])[0] if c else None
        return c, mode

    date_counter, preferred_date_format = _mode_from_list(
        "_date_format_counter", new_fmt.get("date_formats") or []
    )
    list_counter, preferred_list_format = _mode_from_list(
        "_list_format_counter", new_fmt.get("list_formats") or []
    )
    quote_counter, preferred_quote_format = _mode_from_list(
        "_quote_format_counter", new_fmt.get("quote_formats") or []
    )

    # ── structure ───────────────────────────────────────
    new_struct = (new_profile.get("structure") or {}) if isinstance(new_profile.get("structure"), dict) else {}

    def _wavg(prev_key: str, new_val) -> Optional[float]:
        if new_val is None:
            return prev.get(prev_key)
        prev_val = prev.get(prev_key)
        if prev_val is None:
            return float(new_val)
        return round(float(prev_val) * weight_prev + float(new_val) * weight_new, 3)

    avg_paragraph_lines = _wavg("avg_paragraph_lines", new_struct.get("avg_lines_per_paragraph"))
    bullet_ratio = _wavg("bullet_ratio", new_struct.get("bullet_line_ratio"))
    numbered_ratio = _wavg("numbered_ratio", new_struct.get("numbered_line_ratio"))

    # ── punctuation ─────────────────────────────────────
    new_punc = (new_profile.get("punctuation") or {}) if isinstance(new_profile.get("punctuation"), dict) else {}
    punctuation_rate = _wavg("punctuation_rate", new_punc.get("punctuation_rate"))

    return {
        "tone_distribution": merged_dist,
        "dominant_tone": dominant_tone,
        "politeness_level": politeness_level,
        "top_connectives": top_connectives,
        "modality_level": modality_level,
        "preferred_date_format": preferred_date_format,
        "preferred_list_format": preferred_list_format,
        "preferred_quote_format": preferred_quote_format,
        "avg_paragraph_lines": avg_paragraph_lines,
        "bullet_ratio": bullet_ratio,
        "numbered_ratio": numbered_ratio,
        "punctuation_rate": punctuation_rate,
        # 내부 카운터 (다음 누적에 필요) — 언더스코어 prefix로 외부 노출 방지
        "_politeness_counter": polite_counter,
        "_connectives_counter": conn_counter,
        "_modality_counter": modality_counter,
        "_date_format_counter": date_counter,
        "_list_format_counter": list_counter,
        "_quote_format_counter": quote_counter,
    }
