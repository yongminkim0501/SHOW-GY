# 문서의 구조적 특징 추출
import re

BULLET = re.compile(r"^\s*[-*•]\s+")
NUMBERED = re.compile(r"^\s*\d+[\.\)]\s+")

def extract_structure(text: str) -> dict:
    """
    문서의 구조적 특성을 추출한다.

    추출 항목:
    - line_count: 전체 줄 수
    - bullet_line_ratio: 불릿 리스트 줄 비율
    - numbered_line_ratio: 번호 리스트 줄 비율
    - paragraph_count: 문단 수
    - avg_lines_per_paragraph: 문단당 평균 라인 수
    - median_lines_per_paragraph: 문단 라인 수의 중앙값
    - max_paragraph_line_count: 문단 라인 수의 최댓값
    - blank_line_ratio: 빈 줄 비율
    """

    default = {
        "line_count": 0,
        "bullet_line_ratio": 0.0,
        "numbered_line_ratio": 0.0,
        "paragraph_count": 0,
        "avg_lines_per_paragraph": 0.0,
        "median_lines_per_paragraph": 0.0,
        "max_paragraph_line_count": 0,
        "blank_line_ratio": 0.0,
    }
    
    if not text:
        return default

    # 전체 라인 분리
    raw_lines = text.splitlines()
    total_lines_counts = len(raw_lines)

    # 공백이 아닌 라인
    lines = [ln for ln in raw_lines if ln.strip()]
    line_count = len(lines)
    if line_count == 0:
        return default

    # 불릿 및 번호 리스트 라인 수
    bullet_count = sum(1 for ln in lines if BULLET.match(ln))
    numbered_count = sum(1 for ln in lines if NUMBERED.match(ln))

    # 불릿 및 번호 리스트 비율
    bullet_line_ratio = bullet_count / line_count
    numbered_line_ratio = numbered_count / line_count

    # 빈 줄 비율
    blank_lines = sum(1 for ln in raw_lines if ln.strip() == "")
    blank_line_ratio = (
        blank_lines / total_lines_counts
    )

    # 문단 수 및 문단별 라인 수
    paragraphs = [p for p in re.split(r"\n\s*\n+", text) if p.strip()]
    paragraph_count = len(paragraphs)

    paragraph_line_counts = [
        sum(1 for ln in p.splitlines() if ln.strip())
        for p in paragraphs
    ]
    
    # 문단당 평균/중앙값/최대 라인 수
    avg_lines_per_paragraph = (
        line_count / paragraph_count if paragraph_count > 0 else 0.0
    )

    median_lines_per_paragraph = (
        sorted(paragraph_line_counts)[len(paragraph_line_counts) // 2]
        if paragraph_line_counts else 0
    )
    
    max_paragraph_line_count = max(paragraph_line_counts, default=0)

    return {
        "line_count": line_count,
        "bullet_line_ratio": bullet_line_ratio,
        "numbered_line_ratio": numbered_line_ratio,
        "paragraph_count": paragraph_count,
        "avg_lines_per_paragraph": avg_lines_per_paragraph,
        "median_lines_per_paragraph": median_lines_per_paragraph,
        "max_paragraph_line_count": max_paragraph_line_count,
        "blank_line_ratio": blank_line_ratio,
    }
