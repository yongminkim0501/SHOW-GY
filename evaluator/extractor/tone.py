import re


# 종결어미 패턴 목록
ENDING_PATTERNS = {
    "격식체": re.compile(r"(니다|시오)[.!?]?$"),
    "비격식체": re.compile(r"(해요|돼요|어요|예요|세요)[.!?]?$"),
    "평어체": re.compile(r"(이다|었다|였다|한다|했다)[.!?]?$"),
    "개조식": re.compile(r"(임|함|음|됨)(?:[.!?]|\s|$)"),
}

# 라인 시작의 번호 표식 제거
_NUMBER_DOT_PREFIX_RE = re.compile(r"^\s*\d+\.\s*")

# 괄호 내용 제거
_PAREN_RE = re.compile(r"\([^)]*\)")


def _strip_number_prefix(text: str) -> str:
    """
    문장 분리를 방해하는 라인 시작의 번호 표식(예: 1., 2.) 제거
    """
    if not text:
        return ""
    return "\n".join(
        _NUMBER_DOT_PREFIX_RE.sub("", line)
        for line in text.splitlines()
    )


def _remove_parentheses(text: str) -> str:
    """
    종결어미 분석을 방해하는 괄호 안 내용 제거
    """
    return _PAREN_RE.sub(" ", text) if text else ""


def extract_tone(text: str) -> dict:
    """
    문서의 종결어미를 기반으로 어조와 공손도 추정
    
    추출 항목:
    - ending_ratios: 각 종결어미 유형별 등장 비율
    - dominant_style: 가장 많이 사용된 종결어미 유형
    - politeness: 어조의 공손도 수준 (high, mid, low, unknown)
    """
    default = {
        "ending_ratios": {k: 0.0 for k in ENDING_PATTERNS},
        "dominant_style": "unknown",
        "politeness": "unknown",
    }
    if not text:
        return default
    
    text = _strip_number_prefix(text)
    text = _remove_parentheses(text)
    
    sentences = [
        s.strip()
        for s in re.split(r"[.!?]\s*", text)
        if s.strip()
    ]
    total_sentences = len(sentences)
    if total_sentences == 0:
        return default

    counts = {k: 0 for k in ENDING_PATTERNS}

    for sentence in sentences:
        for style, pattern in ENDING_PATTERNS.items():
            if pattern.search(sentence):
                counts[style] += 1

    ending_ratios = {
        style: count / total_sentences
        for style, count in counts.items()
    }

    # 어떤 종결어미에도 매칭되지 않은 경우
    if all(v == 0 for v in counts.values()):
        return {
            "ending_ratios": ending_ratios,
            "dominant_style": "unknown",
            "politeness": "unknown",
        }

    dominant_style = max(counts, key=counts.get)

    if dominant_style == "격식체":
        politeness = "high"
    elif dominant_style == "비격식체":
        politeness = "mid"
    else:
        politeness = "low"

    return {
        "ending_ratios": ending_ratios,
        "dominant_style": dominant_style,
        "politeness": politeness,
    }