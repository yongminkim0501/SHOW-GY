"""여러 문서 프로필을 하나의 기준(reference) 프로필로 집계한다.

per-문서 `build_profile()` 결과(v1.0.0 스키마) 리스트를 받아, 팀장(approver)의
누적 스타일을 대표하는 단일 프로필을 만든다. `score_profiles()`의 reference 로
바로 사용할 수 있는 동일 스키마를 반환한다.

집계 규칙은 `DEFAULT_CONFIG["feature_types"]` 를 따른다.
- numeric      : 산술 평균
- distribution : 키별 비율 평균 후 합 1 정규화
- set          : 다수결 — 문서의 50% 이상에 등장한 항목만 포함
- categorical  : 최빈값 (tone 의 dominant_style/politeness 는 집계 분포에서 파생)
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Mapping

from evaluator.config.defaults import DEFAULT_CONFIG
from evaluator.extractors.version import PROFILE_VERSION


# tone.py 의 politeness_map 과 동일 (집계 dominant_style → politeness 파생용)
_POLITENESS_MAP = {
    "격식체": "high",
    "비격식체": "mid",
    "평어체": "low",
    "개조식": "neutral",
}


def aggregate_profiles(profiles: list[Mapping[str, Any]]) -> dict[str, Any]:
    """문서 프로필 리스트를 단일 기준 프로필로 집계한다.

    Args:
        profiles: `build_profile()` 결과 dict 리스트 (각각 structure/tone/lexical/
                  format/punctuation 영역을 가진 v1.0.0 스키마).

    Returns:
        동일 스키마의 집계 프로필 (version = PROFILE_VERSION).

    Raises:
        ValueError: profiles 가 비어 있는 경우 (cold-start — 기준 없음).
    """
    if not profiles:
        raise ValueError("집계할 문서 프로필이 없습니다.")

    feature_types: dict[str, dict[str, str]] = DEFAULT_CONFIG["feature_types"]
    result: dict[str, Any] = {"version": PROFILE_VERSION}

    for area, features in feature_types.items():
        area_dicts = [_area_mapping(p, area) for p in profiles]
        aggregated: dict[str, Any] = {}
        for feature, ftype in features.items():
            values = [d.get(feature) for d in area_dicts]
            aggregated[feature] = _aggregate_feature(values, ftype, len(profiles))
        result[area] = aggregated

    _finalize_tone(result.get("tone", {}))
    return result


def _area_mapping(profile: Mapping[str, Any], area: str) -> dict[str, Any]:
    value = profile.get(area) if isinstance(profile, Mapping) else None
    return value if isinstance(value, dict) else {}


def _aggregate_feature(values: list[Any], ftype: str, total: int) -> Any:
    if ftype == "numeric":
        return _mean_numeric(values)
    if ftype == "distribution":
        return _mean_distribution(values)
    if ftype == "set":
        return _majority_set(values, total)
    if ftype == "categorical":
        return _mode_categorical(values)
    return None


def _mean_numeric(values: list[Any]) -> float:
    nums = [float(v) for v in values if isinstance(v, (int, float)) and not isinstance(v, bool)]
    if not nums:
        return 0.0
    return sum(nums) / len(nums)


def _mean_distribution(values: list[Any]) -> dict[str, float]:
    dicts = [v for v in values if isinstance(v, dict)]
    if not dicts:
        return {}

    keys: set[str] = set()
    for d in dicts:
        keys.update(d.keys())

    summed = {
        key: sum(float(d.get(key, 0.0) or 0.0) for d in dicts) / len(dicts)
        for key in keys
    }
    total = sum(summed.values())
    if total <= 0:
        return {key: 0.0 for key in keys}
    return {key: value / total for key, value in summed.items()}


def _majority_set(values: list[Any], total: int) -> list[str]:
    counter: Counter[str] = Counter()
    for v in values:
        if isinstance(v, (list, set, tuple)):
            counter.update({item for item in v})  # 문서당 1표 (중복 제거)
    threshold = total / 2.0
    selected = [item for item, count in counter.items() if count >= threshold]
    return sorted(selected)


def _mode_categorical(values: list[Any]) -> Any:
    present = [v for v in values if v is not None and v != ""]
    if not present:
        return None
    return Counter(present).most_common(1)[0][0]


def _finalize_tone(tone: dict[str, Any]) -> None:
    """집계된 ending_ratios 에서 dominant_style/politeness 를 일관되게 재도출."""
    ratios = tone.get("ending_ratios")
    if not isinstance(ratios, dict) or not ratios:
        return

    real = {k: v for k, v in ratios.items() if k and k != "unknown" and isinstance(v, (int, float)) and v > 0}
    if not real:
        tone["dominant_style"] = "unknown"
        tone["politeness"] = "unknown"
        return

    dominant = max(real, key=real.get)
    tone["dominant_style"] = dominant
    tone["politeness"] = _POLITENESS_MAP.get(dominant, "unknown")
