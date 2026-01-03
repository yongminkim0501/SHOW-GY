# 문서의 형식(날짜, 리스트, 인용구 등) 추출
import re

DATE_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("YYYY-MM-DD", re.compile(r"\b\d{4}-\d{1,2}-\d{1,2}\b")),
    ("YYYY.MM.DD", re.compile(r"\b\d{4}\.\d{1,2}\.\d{1,2}\b")),
    ("YYYY/MM/DD", re.compile(r"\b\d{4}/\d{1,2}/\d{1,2}\b")),
]

LIST_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("dash", re.compile(r"^\s*-\s+")),
    ("asterisk", re.compile(r"^\s*\*\s+")),
    ("bullet", re.compile(r"^\s*•\s+")),
    ("number_dot", re.compile(r"^\s*\d+\.\s+")),
    ("number_paren", re.compile(r"^\s*\d+\)\s+")),
]

QUOTE_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("double_ascii", re.compile(r'"')),
    ("single_ascii", re.compile(r"'")),
    ("double_curly", re.compile(r"[“”]")),
    ("single_curly", re.compile(r"[‘’]")),
]

def extract_formats(text: str) -> dict[str, list[str]]:
    """
    문서에서 사용된 날짜, 리스트, 인용구 형식을 추출한다.
    
    추출 항목:
    - date_formats: 사용된 날짜 형식 목록
    - list_formats: 사용된 리스트 형식 목록
    - quote_formats: 사용된 인용구 형식 목록
    """

    date_formats: set[str] = set()
    list_formats: set[str] = set()
    quote_formats: set[str] = set()

    if not text:
        return {
            "date_formats": [],
            "list_formats": [],
            "quote_formats": [],
        }
    
    # 날짜 형식 검사
    for name, pattern in DATE_PATTERNS:
        if pattern.search(text):
            date_formats.add(name)
    
    # 리스트 형식 검사
    for line in text.splitlines():
        for name, pattern in LIST_PATTERNS:
            if pattern.match(line):
                list_formats.add(name)

    # 인용구 형식 검사
    for name, pattern in QUOTE_PATTERNS:
        if pattern.search(text):
            quote_formats.add(name)
    
    return {
        "date_formats": sorted(date_formats),
        "list_formats": sorted(list_formats),
        "quote_formats": sorted(quote_formats),
    }
