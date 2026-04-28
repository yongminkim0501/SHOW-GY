from ..util import clamp

from typing import Dict, List, Any

def handle_numeric(ref: float, inp: float, eps: float, dmax: float) -> Dict[str, Any]:
    """
    수치형 feature 비교 결과 생성

    거리:
        d = |inp - ref| / max(|ref|, eps)
        - dmax를 초과하는 거리는 dmax로 캡핑
    점수:
        score = 100 * (1 - clamp(d, 0, dmax) / dmax)
    """
    if ref is None or inp is None:
        return {
            "type": "numeric", 
            "missing": True
        }

    scale = max(abs(ref), eps)
    d = abs(inp - ref) / scale

    d_cap = min(d, dmax)
    score = 100.0 * (1.0 - d_cap / dmax)

    return {
        "type": "numeric", 
        "distance": round(d, 4), 
        "score": round(score,2),
    }


def handle_categorical(ref, inp) -> dict:
    """
    범주형 feature 비교 결과 생성
    - ref == inp 이면 거리 0, 점수 100
    - 다르면 거리 1, 점수 0
    """
    if ref is None or inp is None:
        return {
            "type": "categorical", 
            "missing": True
        }

    is_equal = (ref == inp)

    return {
        "type": "categorical", 
        "distance": 0.0 if is_equal else 1.0, 
        "score": 100.0 if is_equal else 0.0,
        }


def handle_set(ref: List[Any], inp: List[Any]) -> Dict[str, Any]:
    """
    집합형 feature 비교 결과 생성 (자카드 유사도)
    """
    if ref is None or inp is None:
        return {
            "type": "set",
            "missing": True
        }
    

    if not ref and not inp:
        return {
            "type": "set",
            "ref": [], "input": [],
            "distance": 0.0,
            "score": 100.0,
            "ref_only": [], "input_only": [], "common": []
        }
    
    A = set(ref)
    B = set(inp)
    
    inter = A & B
    union = A | B
    
    j = len(inter) / len(union)

    return {
        "type": "set",
        "distance": round(1.0 - j, 4),
        "score": round(100.0 * j, 2),
        "ref_only": sorted(list(A - B)),
        "input_only": sorted(list(B - A)),
        "common": sorted(list(inter)),
    }


def handle_distribution(ref: Dict[str, float], inp: Dict[str, float]) -> Dict[str, Any]:
    """
    분포형 feature 비교 결과 생성 (L1 Distance)
    """
    if ref is None or inp is None:
        return {
            "type": "distribution",
            "missing": True
        }
    
    keys = set(ref.keys()) | set(inp.keys())
    l1 = 0.0

    per_key = {}
    for key in keys:
        r = float(ref.get(key, 0.0))
        x = float(inp.get(key, 0.0))
        diff = abs(r - x)
        l1 += diff
        per_key[key] = round(diff, 4)

    
    l1_cap = clamp(l1, 0.0, 2.0)
    score = 100.0 * (1.0 - l1_cap / 2.0)

    return {
        "type": "distribution",
        "distance": round(l1, 4),
        "score": round(score, 2),
        "per_key_difference": {k: round(v, 4) for k, v in per_key.items()},
    }