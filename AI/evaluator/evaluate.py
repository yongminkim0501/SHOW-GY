"""문서 평가 진입 함수 (순수 룰베이스, 모델 비의존).

eval_models 의 vLLM 기반 평가 흐름에서 점수 계산 부분만 떼어낸 in-process 함수다.
입력 문서를 프로필화하고 기준 프로필과 비교해 점수/영역별 점수를 돌려준다.
피드백 문장 생성은 호출부(챗봇 dispatcher LLM)가 담당한다.
"""

from __future__ import annotations

from typing import Any, Mapping, Optional

from evaluator.extractors.profile import build_profile
from evaluator.scoring.score_profiles import score_profiles


def evaluate_against_reference(
    text: str,
    reference_profile: Mapping[str, Any],
    config: Optional[Mapping[str, Any]] = None,
) -> dict[str, Any]:
    """평가 대상 텍스트를 기준 프로필과 비교해 점수를 계산한다.

    Args:
        text: 평가 대상 plain text (HTML 이면 호출 전에 텍스트로 변환해 전달).
        reference_profile: 기준 프로필 (단일 문서 또는 aggregate_profiles 결과).
        config: scoring config override (없으면 DEFAULT_CONFIG).

    Returns:
        {
          "final_score": float,
          "category_scores": {structure, tone, lexical, format, punctuation},
          "penalties": list[dict],
          "input_profile_version": str | None,
          "reference_profile_version": str | None,
        }

    Raises:
        ValueError: text 가 비어 있는 경우 (build_profile 이 발생).
    """
    input_profile = build_profile(text)
    raw = score_profiles(dict(reference_profile), input_profile, dict(config) if config else None)

    return {
        "final_score": raw["score"],
        "category_scores": raw["sub_scores"],
        "penalties": raw.get("penalties", []),
        "input_profile_version": input_profile.get("version"),
        "reference_profile_version": dict(reference_profile).get("version"),
        # 방향성 피드백용 — LLM 이 "늘려라/줄여라"를 정확히 판단하도록 현재값/기준값을 함께 전달
        "input_profile": input_profile,
        "reference_profile": dict(reference_profile),
    }
