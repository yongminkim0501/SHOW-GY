"""Quill/HTML 본문을 evaluator.build_profile 용 plain text 로 변환.

build_profile 의 structure/format extractor 는 줄 단위·리스트 마커(`- `, `1. `)를
보고 구조를 추정하므로, HTML 태그를 단순 제거하면 목록/문단 정보가 사라진다.
이 변환기는 블록 요소마다 줄바꿈을 보존하고 <li> 에 리스트 마커를 복원한다.
"""

from __future__ import annotations

import re

from bs4 import BeautifulSoup, NavigableString


_BLOCK_TAGS = [
    "p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6",
    "blockquote", "tr", "pre", "section", "article",
]


def html_to_text(html: str) -> str:
    """HTML 문자열을 줄/목록 구조를 보존한 plain text 로 변환한다.

    HTML 태그가 없으면 원문을 그대로(정리만 해서) 반환한다.
    """
    if not html or not html.strip():
        return ""

    if "<" not in html:  # 이미 plain text
        return _collapse_blank_lines(html.strip())

    soup = BeautifulSoup(html, "html.parser")

    # <br> → 줄바꿈
    for br in soup.find_all("br"):
        br.replace_with("\n")

    # 리스트 마커 복원 (직계 li 만 대상; 중첩은 각 ol/ul 에서 따로 처리됨)
    for ol in soup.find_all("ol"):
        for idx, li in enumerate(ol.find_all("li", recursive=False), start=1):
            li.insert(0, NavigableString(f"{idx}. "))
    for ul in soup.find_all("ul"):
        for li in ul.find_all("li", recursive=False):
            li.insert(0, NavigableString("- "))

    # 블록 요소 끝마다 줄바꿈 삽입
    for tag in soup.find_all(_BLOCK_TAGS):
        tag.append(NavigableString("\n"))

    text = soup.get_text()
    return _collapse_blank_lines(text)


def _collapse_blank_lines(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [ln.rstrip() for ln in text.split("\n")]
    # 빈 줄 3개 이상 → 2개로 축소
    out: list[str] = []
    blank_run = 0
    for ln in lines:
        if ln.strip():
            blank_run = 0
            out.append(ln)
        else:
            blank_run += 1
            if blank_run <= 1:
                out.append("")
    return "\n".join(out).strip()
