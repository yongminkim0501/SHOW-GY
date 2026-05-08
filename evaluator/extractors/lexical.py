from .util import _QUOTE, _PAREN

import logging
import re
from typing import Dict, Any

logger = logging.getLogger(__name__)

# 연결어 목록
CONNECTIVES = [
    # 추가
    "그리고", "또한", "게다가", "더구나", "더욱이", "뿐만 아니라",
    # 대비
    "하지만", "그러나", "반면에", "이에 반해", "이와 달리", "그럼에도 불구하고", "한편",
    # 인과
    "따라서", "결과적으로",
    # 설명 / 예시
    "즉", "예를 들어", "이와 같이",
    # 요약 / 결론
    "요컨대", "요약하면", "요약하자면", "결론적으로",
]

# 완곡어구 목록
HEDGES = [
    # 추측 / 불확실
    "아마도", "어쩌면", "추정", "추측", "가능성", "잠재적",
    # 부분성 / 제한
    "일부", "부분적", "어느 정도", "제한적",
    # 완곡
    "약간", "다소", "대략", "대체로", 
    # 빈도
    "종종", "때때로", "가끔", "흔히", "대개", "보통",
    # 조건
    "경우에 따라", "상황에 따라", "만약",
]


def _preprocess_text(text: str) -> str:
    """
    연결어 및 완곡어 탐지를 방해하는 요소 제거
    
    제거 대상:
    - 인용문: "..." 또는 '...'
    - 괄호 안 내용: (...)
    """
    if not text:
        return ""
    
    t = text
    t = _QUOTE.sub(" ", t)
    t = _PAREN.sub(" ", t)

    return t


def extract_connectives(text: str) -> Dict[str, Any]:
    """
    문서에서 연결어와 완곡성을 추출한다.
    
    추출 항목:
    - connectives: 사용된 연결어 목록
    - modality: 문서의 완곡성 수준 (low, medium, high)
    """
    default = {
        "connectives": [],
        "modality": "low",
    }
    if not text:
        return default
    
    word_count = len(text.split())
    clean_text = _preprocess_text(text)
    
    # 연결어 탐지
    connectives = []
    for c in CONNECTIVES:
        if re.search(rf"(?:\s|^){re.escape(c)}(?:\s|[.,!?]|$)", clean_text):
            connectives.append(c)

    # 완곡성 판정
    hedges = 0
    for h in HEDGES:
        hedges += len(re.findall(re.escape(h), clean_text))
    logger.debug(hedges)

    hedge_density = (hedges / word_count) * 100
    if hedge_density >= 5:
        modality = "high"
    elif hedge_density >= 2:
        modality = "medium"
    else:
        modality = "low"

    return {
        "connectives": connectives,
        "modality": modality,
    }