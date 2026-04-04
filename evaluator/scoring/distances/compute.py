from ..util import safe_get
from .handlers import (
    handle_numeric, 
    handle_categorical, 
    handle_set, 
    handle_distribution,
)

from typing import Dict, Any
def compute_distance(ref: Dict[str, Any], inp: Dict[str, Any], config: Dict[str, Any]) -> Dict[str, Any]:
    """
    두 프로파일 간의 feature별 거리와 점수 계산

    config["feature_types"]에 정의된 모든 feature 경로를 순회
    - safe_get으로 각 feature 값 추출
    - feature 타입에 따라 적절한 핸들러 호출
    - feature별 비교 결과 딕셔너리 생성
    """
    
    dist_config = config.get("distance", {})
    eps = float(dist_config.get("eps", 1e-6))
    dmax = float(dist_config.get("dmax", 1.0))
    feature_types = config.get("feature_types", {})

    handlers = {
        "numeric": lambda r, i: handle_numeric(r, i, eps, dmax),
        "categorical": handle_categorical,
        "set": handle_set,
        "distribution": handle_distribution,
    }

    results = {}
    
    for group, feats in feature_types.items():
        for name, ftype in feats.items():
            path = f"{group}.{name}"

            ref_val = safe_get(ref, path)
            inp_val = safe_get(inp, path)

            if ref_val is None or inp_val is None:
                results[path] = {"status": "missing_value"}
                continue
            
            handler = handlers.get(ftype)
            if handler:
                try:
                    results[path] = handler(ref_val, inp_val)
                except Exception as e:
                    results[path] = {"error": str(e), "type": ftype}
            else:
                results[path] = {"type": ftype, "unsupported": True}
    return results