from .util import clamp

from typing import Dict, List, Any

def aggregate_score(sub_scores: Dict[str, float], penalties: List[Dict[str, Any]], config: Dict[str, Any]) -> Dict[str, Any]:
    """
    영역별 점수와 패널티를 합산하여 최종 점수 계산
    
    수행 작업
    - 영역별 가중치에 따른 가중 평균 점수 계산
    - 패널티 점수 합산
    - 최종 점수 계산 (0~100 범위 내 클램핑)
    """
    weight = config.get("weights", {})

    weight_sum = sum(float(w) for w in weight.values())

    base = 0.0
    for category, w in weight.items():
        score = float(sub_scores.get(category, 0.0))
        base += float(w) * score

    penalty_points = sum(float(p.get("points", 0)) for p in (penalties or []))

    final_score = round(clamp(base - penalty_points, 0.0, 100.0), 2)

    return {
        "base_score": round(clamp(base, 0.0, 100.0), 2),
        "penalty_points": penalty_points,
        "final_score": final_score,
        "weight_sum": weight_sum,
    }