"""evaluator.evaluate.evaluate_against_reference 테스트."""
import pytest

from evaluator.evaluate import evaluate_against_reference
from evaluator.extractors.profile import build_profile


class TestEvaluateAgainstReference:
    def test_identical_profile_high_score(self):
        text = "본 보고서는 데이터 분석을 합니다. 결론은 다음과 같습니다."
        ref = build_profile(text)
        out = evaluate_against_reference(text, ref)
        assert out["final_score"] >= 90.0

    def test_different_profile_lower_score(self):
        ref = build_profile("본 보고서는 데이터 분석을 합니다. AWS를 활용하였습니다. 결론은 다음과 같습니다.")
        out = evaluate_against_reference("- 대충 이거\n- 저거\n- ㅋㅋ 뭐 이런거", ref)
        assert out["final_score"] < 90.0

    def test_return_contract(self):
        ref = build_profile("격식체 문서입니다. 분석을 진행합니다.")
        out = evaluate_against_reference("분석을 진행합니다.", ref)
        assert set(["final_score", "category_scores", "penalties",
                    "input_profile_version", "reference_profile_version"]).issubset(out)
        assert set(out["category_scores"]) == {"structure", "tone", "lexical", "format", "punctuation"}
        assert out["reference_profile_version"] == "v1.0.0"

    def test_empty_text_raises(self):
        ref = build_profile("문서입니다.")
        with pytest.raises(ValueError):
            evaluate_against_reference("   ", ref)
