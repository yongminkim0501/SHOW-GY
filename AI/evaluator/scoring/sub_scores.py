from typing import Dict, Any

CATEGORIES = {"structure", "tone", "lexical", "format", "punctuation"}

def compute_sub_scores(distances: Dict[str, Any]) -> Dict[str, float]:
    """
    feature별 스코어를 카테고리별로 묶어 평균 서브스코어 계산
    - records에 점수가 있는 경우에만 포함
    """
    bucket = {key: [] for key in CATEGORIES}

    for path, record in distances.items():
        if record.get("missing") or record.get("unsupported") or "error" in record:
            continue

        if "score" not in record:
            continue

        category = path.split(".", 1)[0]

        if category in bucket:
            bucket[category].append(float(record["score"]))

    sub_scores = {}
    for category, scores in bucket.items():
        if scores:
            avg_score = sum(scores) / len(scores)
            sub_scores[category] = round(avg_score, 2)
        else:
            sub_scores[category] = 0.0
    
    return sub_scores