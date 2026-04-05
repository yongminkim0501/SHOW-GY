from evaluator.config.defaults import DEFAULT_CONFIG
from evaluator.scoring.distances.compute import compute_distance
from evaluator.scoring.sub_scores import compute_sub_scores
from evaluator.scoring.penalties import apply_penalties
from evaluator.scoring.aggregate import aggregate_score

from typing import Dict, Any

def score_profiles(ref: Dict[str, Any], inp: Dict[str, Any], config: Dict[str, Any] = None) -> Dict[str, Any]:
    """
    레퍼런스 프로필과 입력 프로필을 비교하여 최종 점수 계산

    출력:
        - score: 최종 점수
        - sub_scores: 카테고리별 점수
        - penalties: 적용된 감점 리스트
        - distances: 각 피처별 거리 및 점수 기록
        - meta: 추가 메타 정보
    """
    cfg = DEFAULT_CONFIG.copy()
    if config:
        cfg.update(config)

    distance = compute_distance(ref, inp, cfg)

    sub_score = compute_sub_scores(distance)

    penalties = apply_penalties(ref, inp, cfg)

    agg = aggregate_score(sub_score, penalties, cfg)

    return {
        "score": agg["final_score"],
        "sub_scores": sub_score,
        "penalties": penalties,
        "distances": distance,
        "meta": agg,
        "version": {
            "reference": ref.get("version"),
            "input": inp.get("version"),
        },
    }
    