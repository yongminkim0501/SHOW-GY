from .util import _NUMBERED, _PAREN, _QUOTE

import logging
import re
from typing import Dict, Any, List
from kiwipiepy import Kiwi


logger = logging.getLogger(__name__)

kiwi = Kiwi()

# 종결어미 패턴 목록
ENDING_PATTERNS = {
    "격식체": ["니다", "ㅂ시오", "ㅂ니까"],
    "비격식체": ["요", "죠"],
    "개조식": ["임", "함", "음", "됨", "기" , "ᆷ"],
    "평어체": ["다", "까", "시오", "니까"],
}

def _preprocess_text(text: str) -> str:
    """
    텍스트 분석 전 불필요한 노이즈 제거

    노이즈 항목:
    - 숫자 넘버링
    - 괄호 및 그 내용
    - 인용구
    """
    if not text:
        return ""
    text = _QUOTE.sub(" ", text)
    text = _PAREN.sub(" ", text)
    text = _NUMBERED.sub("", text)
    return text


def _identify_style(tokens: List[Any]) -> str:
    """
    형태소 토큰을 분석하여 해당 문장의 어조 판별
    """
    valid_tokens = [t for t in tokens if not t.tag.startswith('S')]
    if not valid_tokens:
        return "unknown"

    last_token = valid_tokens[-1]
    form =last_token.form
    tag = last_token.tag

    if tag in ("EF", "ETN"):
        logger.debug(last_token)
        for style, patterns in ENDING_PATTERNS.items():
            if any(form.endswith(p) for p in patterns):
                return style
            
    if tag.startswith("N"):
        logger.debug(last_token)
        return "개조식"
                
    return "unknown" 


def extract_tone(text: str) -> Dict[str, Any]:
    """
    문서의 종결어미를 기반으로 어조와 공손도 추정
    
    추출 항목:
    - ending_ratios: 각 종결어미 유형별 등장 비율
    - dominant_style: 가장 많이 사용된 종결어미 유형
    - politeness: 어조의 공손도 수준 (high, mid, low, unknown)
    """
    default = {
        "ending_ratios": {k: 0.0 for k in list(ENDING_PATTERNS.keys()) + ["unknown"]},
        "dominant_style": "unknown",
        "politeness": "unknown",
    }

    clean_text = _preprocess_text(text)
    if not clean_text.strip():
        return default
    
    sentences = kiwi.split_into_sents(clean_text)
    total_sentences = len(sentences)
    logger.debug(total_sentences)
    if total_sentences == 0:
        return default

    counts = {k: 0 for k in ENDING_PATTERNS}
    unknown_count = 0

    for s in sentences:
        logger.debug(s.text)
        tokens = kiwi.tokenize(s.text)
        style = _identify_style(tokens)

        if style in counts:
            counts[style] += 1
        else:
            unknown_count += 1

    ending_ratios = {k: counts[k] / total_sentences for k in ENDING_PATTERNS}
    ending_ratios["unknown"] = unknown_count / total_sentences

    if sum(counts.values()) == 0:
        return {
            "ending_ratios": ending_ratios,
            "dominant_style": "unknown",
            "politeness": "unknown",
        }

    dominant_style = max(counts, key=counts.get)

    politeness_map = {
        "격식체": "high",
        "비격식체": "mid",
        "평어체": "low",
        "개조식": "neutral"
    }

    return {
        "ending_ratios": ending_ratios,
        "dominant_style": dominant_style,
        "politeness": politeness_map.get(dominant_style, "unknown"),
    }