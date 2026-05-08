import re
from typing import Dict, List

DATE_PATTERNS = [
    ("YYYY-MM-DD", re.compile(r"\b(?:\d{4}|\d{2})-\d{1,2}-\d{1,2}\b")),
    ("YYYY.MM.DD", re.compile(r"\b(?:\d{4}|\d{2})\.\d{1,2}\.\d{1,2}\b")),
    ("YYYY/MM/DD", re.compile(r"\b(?:\d{4}|\d{2})/\d{1,2}/\d{1,2}\b")),
]

LIST_PATTERNS = [
    ("dash", re.compile(r"^\s*-\s+")),
    ("asterisk", re.compile(r"^\s*\*\s+")),
    ("bullet", re.compile(r"^\s*[•◦‣]\s+")),
    ("number_dot", re.compile(r"^\s*\d+\.\s+")),
    ("number_paren", re.compile(r"^\s*\d+\)\s+")),
]

QUOTE_PATTERNS = [
    ("ascii_quotes", re.compile(r"[\"']")),
    ("curly_quotes", re.compile(r"[“”‘’]")),
]

def extract_formats(text: str) -> Dict[str, List[str]]:
    """
    문서에서 사용된 날짜, 리스트, 인용구 형식을 추출한다.
    
    추출 항목:
    - date_formats: 사용된 날짜 형식 목록
    - list_formats: 사용된 리스트 형식 목록
    - quote_formats: 사용된 인용구 형식 목록
    """
    default = {
        "date_formats": [],
        "list_formats": [],
        "quote_formats": [],
    }


    date_formats = set()
    list_formats = set()
    quote_formats = set()

    if not text:
        return default
    
    # 날짜 형식 검사
    for name, pattern in DATE_PATTERNS:
        if pattern.search(text):
            date_formats.add(name)
    
    # 리스트 형식 검사
    for line in text.splitlines():
        line = line.lstrip()
        for name, pattern in LIST_PATTERNS:
            if pattern.match(line):
                list_formats.add(name)
                break

    # 인용구 형식 검사
    for name, pattern in QUOTE_PATTERNS:
        if pattern.search(text):
            quote_formats.add(name)
    
    return {
        "date_formats": sorted(list(date_formats)),
        "list_formats": sorted(list(list_formats)),
        "quote_formats": sorted(list(quote_formats)),
    }
