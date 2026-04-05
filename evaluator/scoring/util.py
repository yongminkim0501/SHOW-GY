from typing import Dict, Any

def clamp(value: float, low: float, high: float) -> float:
    """
    주어진 값을 [Low, High] 범위로 클램프
    """
    t_low = min(low, high)
    t_high = max(low, high)
    return max(t_low, min(value, t_high))


def safe_get(data: Dict[str, Any], path: str, default: Any = None) -> Any:
    """
    점 경로를 사용해 중첩된 딕셔너리에서 안전하게 값 조회
    Extractor가 생성한 프로파일에서 값을 가져올 때 사용
    """
    if data is None or not path:
        return default
    
    current = data
    keys = path.split(".")

    for key in keys:
        if isinstance(current, dict) and key in current:
            current = current[key]
        else:
            return default
        
    return current