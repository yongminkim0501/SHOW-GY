"""evaluator.aggregation.aggregate_profiles 테스트.

- numeric 평균 / distribution 정규화 / set 다수결(>=50%) / categorical 최빈
- tone dominant_style/politeness 재도출
- 빈 리스트 ValueError
- build_profile 결과를 실제로 집계 → score_profiles reference 로 사용 가능
"""
import pytest

from evaluator.aggregation import aggregate_profiles
from evaluator.extractors.profile import build_profile
from evaluator.extractors.version import PROFILE_VERSION
from evaluator.scoring.score_profiles import score_profiles


def _profile(structure=None, tone=None, lexical=None, fmt=None, punctuation=None):
    return {
        "version": PROFILE_VERSION,
        "structure": structure or {},
        "tone": tone or {},
        "lexical": lexical or {},
        "format": fmt or {},
        "punctuation": punctuation or {},
    }


class TestAggregateBasics:
    def test_empty_raises(self):
        with pytest.raises(ValueError):
            aggregate_profiles([])

    def test_version_stamped(self):
        out = aggregate_profiles([_profile()])
        assert out["version"] == PROFILE_VERSION

    def test_single_profile_numeric_passthrough(self):
        p = _profile(structure={"line_count": 10, "bullet_line_ratio": 0.5})
        out = aggregate_profiles([p])
        assert out["structure"]["line_count"] == 10
        assert out["structure"]["bullet_line_ratio"] == 0.5


class TestNumericMean:
    def test_mean_across_profiles(self):
        out = aggregate_profiles([
            _profile(structure={"line_count": 10}),
            _profile(structure={"line_count": 20}),
            _profile(structure={"line_count": 30}),
        ])
        assert out["structure"]["line_count"] == 20.0

    def test_missing_numeric_defaults_zero(self):
        out = aggregate_profiles([_profile(), _profile()])
        assert out["structure"]["line_count"] == 0.0


class TestDistribution:
    def test_ratio_mean_and_normalized(self):
        out = aggregate_profiles([
            _profile(tone={"ending_ratios": {"격식체": 1.0, "비격식체": 0.0}}),
            _profile(tone={"ending_ratios": {"격식체": 0.0, "비격식체": 1.0}}),
        ])
        ratios = out["tone"]["ending_ratios"]
        assert abs(ratios["격식체"] - 0.5) < 1e-9
        assert abs(ratios["비격식체"] - 0.5) < 1e-9
        assert abs(sum(ratios.values()) - 1.0) < 1e-9


class TestSetMajority:
    def test_item_in_majority_kept(self):
        # "그리고" 3/3, "또한" 2/3, "즉" 1/3 → 그리고/또한 채택 (>=50%)
        out = aggregate_profiles([
            _profile(lexical={"connectives": ["그리고", "또한"]}),
            _profile(lexical={"connectives": ["그리고", "또한", "즉"]}),
            _profile(lexical={"connectives": ["그리고"]}),
        ])
        conns = out["lexical"]["connectives"]
        assert "그리고" in conns
        assert "또한" in conns
        assert "즉" not in conns

    def test_exactly_half_kept(self):
        # 2개 문서 중 1개 등장 = 50% → 채택
        out = aggregate_profiles([
            _profile(fmt={"list_formats": ["dash"]}),
            _profile(fmt={"list_formats": []}),
        ])
        assert out["format"]["list_formats"] == ["dash"]


class TestCategoricalAndTone:
    def test_modality_mode(self):
        out = aggregate_profiles([
            _profile(lexical={"modality": "low"}),
            _profile(lexical={"modality": "low"}),
            _profile(lexical={"modality": "high"}),
        ])
        assert out["lexical"]["modality"] == "low"

    def test_dominant_style_derived_from_ratios(self):
        out = aggregate_profiles([
            _profile(tone={"ending_ratios": {"격식체": 0.8, "비격식체": 0.2, "unknown": 0.0},
                           "dominant_style": "격식체", "politeness": "high"}),
            _profile(tone={"ending_ratios": {"격식체": 0.6, "비격식체": 0.4, "unknown": 0.0},
                           "dominant_style": "격식체", "politeness": "high"}),
        ])
        assert out["tone"]["dominant_style"] == "격식체"
        assert out["tone"]["politeness"] == "high"

    def test_no_real_tone_is_unknown(self):
        out = aggregate_profiles([
            _profile(tone={"ending_ratios": {"unknown": 1.0}}),
        ])
        assert out["tone"]["dominant_style"] == "unknown"
        assert out["tone"]["politeness"] == "unknown"


class TestIntegrationWithScoring:
    def test_aggregated_reference_scores_against_input(self):
        docs = [
            "본 보고서는 데이터 분석 결과를 정리합니다. 결론은 다음과 같습니다.",
            "본 분석은 매출 추이를 검토합니다. 시사점은 아래와 같습니다.",
        ]
        profiles = [build_profile(d) for d in docs]
        reference = aggregate_profiles(profiles)

        inp = build_profile("- 대충 메모\n- ㅋㅋ 정리 안 됨\n- 그냥 끄적")
        result = score_profiles(reference, inp)
        assert "score" in result
        assert 0.0 <= result["score"] <= 100.0
