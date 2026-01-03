import re

# 문장 부호 목록
PUNCTUATION_CHARS = [",", ":", ";", "(", "[", "{"]

# 괄호 계열 문자 목록
PAREN_CHARS = ["(", "{", "["]


def extract_punctuation(text: str) -> dict[str, float]:
    """
    문서의 문장 부호 및 기호 사용 습관 추출

    추출 항목:
    - punctuation_rate: 전체 문자 대비 문장 부호 비율
    - paren_density: 전체 문자 대비 괄호 사용 비율
    - colon_ratio: 전체 문자 대비 콜론 사용 비율
    """
    default = {
        "punctuation_rate": 0.0,
        "paren_density": 0.0,
        "colon_ratio": 0.0,
    }
    if not text:
        return default

    total_char_count = len(text)

    punctuation_count = sum(text.count(ch) for ch in PUNCTUATION_CHARS)
    paren_count = sum(text.count(ch) for ch in PAREN_CHARS)
    colon_count = text.count(":")

    return {
        "punctuation_rate": punctuation_count / total_char_count,
        "paren_density": paren_count / total_char_count,
        "colon_ratio": colon_count / total_char_count,
    }