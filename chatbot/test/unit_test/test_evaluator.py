"""
evaluator 모듈 테스트
- extractors: build_profile, 각 extractor unit 테스트
- scoring: score_profiles, distance handlers, penalties
- edge: 빈 텍스트, 특수문자, 극단적 입력
"""
import pytest
from evaluator.extractors.profile import build_profile
from evaluator.extractors.structure import extract_structure
from evaluator.extractors.tone import extract_tone
from evaluator.extractors.lexical import extract_connectives
from evaluator.extractors.format import extract_formats
from evaluator.extractors.punctuation import extract_punctuation
from evaluator.extractors.normalize import normalize_text
from evaluator.scoring.score_profiles import score_profiles
from evaluator.scoring.distances.handlers import (
    handle_numeric,
    handle_categorical,
    handle_set,
    handle_distribution,
)
from evaluator.scoring.penalties import apply_penalties
from evaluator.scoring.aggregate import aggregate_score
from evaluator.scoring.sub_scores import compute_sub_scores
from evaluator.config.defaults import DEFAULT_CONFIG


# ===== extractors unit tests =====

class TestNormalize:
    def test_crlf_to_lf(self):
        assert normalize_text("a\r\nb\rc") == "a\nb\nc"

    def test_tab_to_space(self):
        assert normalize_text("a\tb") == "a b"

    def test_strip(self):
        assert normalize_text("  hello  ") == "hello"


class TestStructure:
    def test_basic_structure(self):
        text = "첫 번째 줄\n두 번째 줄\n세 번째 줄"
        result = extract_structure(text)
        assert result["line_count"] == 3
        assert result["paragraph_count"] == 1
        assert result["blank_line_ratio"] == 0.0

    def test_bullet_detection(self):
        text = "- 항목1\n- 항목2\n일반 문장"
        result = extract_structure(text)
        assert result["bullet_line_ratio"] == pytest.approx(2 / 3)

    def test_numbered_detection(self):
        text = "1. 첫째\n2. 둘째\n일반"
        result = extract_structure(text)
        assert result["numbered_line_ratio"] == pytest.approx(2 / 3)

    def test_paragraphs(self):
        text = "문단1 줄1\n문단1 줄2\n\n문단2 줄1"
        result = extract_structure(text)
        assert result["paragraph_count"] == 2

    def test_blank_lines(self):
        text = "줄1\n\n줄2\n\n\n줄3"
        result = extract_structure(text)
        assert result["blank_line_ratio"] > 0

    def test_empty_text(self):
        result = extract_structure("")
        assert result["line_count"] == 0

    def test_whitespace_only(self):
        result = extract_structure("   \n   \n   ")
        assert result["line_count"] == 0


class TestTone:
    def test_formal_style(self):
        text = "본 제안서는 데이터 분석을 목적으로 합니다. 인프라를 설계하였습니다."
        result = extract_tone(text)
        assert result["dominant_style"] == "격식체"
        assert result["politeness"] == "high"

    def test_empty_text(self):
        result = extract_tone("")
        assert result["dominant_style"] == "unknown"


class TestLexical:
    def test_connectives_found(self):
        text = "따라서 결론을 내릴 수 있습니다. 하지만 추가 검토가 필요합니다."
        result = extract_connectives(text)
        assert "따라서" in result["connectives"]
        assert "하지만" in result["connectives"]

    def test_no_connectives(self):
        text = "간단한 문장입니다."
        result = extract_connectives(text)
        assert result["connectives"] == []

    def test_modality_high(self):
        text = "아마도 어쩌면 추정 가능성 잠재적 일부 부분적 어느 정도 제한적 약간 다소 대략 대체로"
        result = extract_connectives(text)
        assert result["modality"] == "high"

    def test_empty(self):
        result = extract_connectives("")
        assert result["modality"] == "low"


class TestFormat:
    def test_date_formats(self):
        text = "날짜: 2026-04-08 그리고 2026.04.08"
        result = extract_formats(text)
        assert "YYYY-MM-DD" in result["date_formats"]
        assert "YYYY.MM.DD" in result["date_formats"]

    def test_list_formats(self):
        text = "- 첫째\n* 둘째\n1. 셋째"
        result = extract_formats(text)
        assert "dash" in result["list_formats"]
        assert "asterisk" in result["list_formats"]
        assert "number_dot" in result["list_formats"]

    def test_quote_formats(self):
        text = '그는 "좋습니다"라고 말했다.'
        result = extract_formats(text)
        assert "ascii_quotes" in result["quote_formats"]

    def test_empty(self):
        result = extract_formats("")
        assert result["date_formats"] == []


class TestPunctuation:
    def test_basic(self):
        text = "안녕하세요, 반갑습니다: 감사합니다."
        result = extract_punctuation(text)
        assert result["punctuation_rate"] > 0

    def test_paren_density(self):
        text = "함수(파라미터) 호출 [배열] 사용"
        result = extract_punctuation(text)
        assert result["paren_density"] > 0

    def test_empty(self):
        result = extract_punctuation("")
        assert result["punctuation_rate"] == 0.0
        assert result["paren_density"] == 0.0


# ===== build_profile integration =====

class TestBuildProfile:
    def test_full_profile(self):
        text = """보고서 제목
1. 본 보고서는 클라우드 시스템을 분석합니다.
2. AWS와 GCP를 비교하였습니다.
3. 따라서 AWS가 더 적합합니다.
"""
        profile = build_profile(text)
        assert profile["version"] == "v1.0.0"
        assert "structure" in profile
        assert "tone" in profile
        assert "lexical" in profile
        assert "format" in profile
        assert "punctuation" in profile
        assert profile["structure"]["line_count"] > 0

    def test_empty_raises(self):
        with pytest.raises(ValueError):
            build_profile("")

    def test_whitespace_raises(self):
        with pytest.raises(ValueError):
            build_profile("   \n   ")


# ===== scoring unit tests =====

class TestDistanceHandlers:
    def test_numeric_identical(self):
        result = handle_numeric(10.0, 10.0, 1e-6, 1.0)
        assert result["score"] == 100.0
        assert result["distance"] == 0.0

    def test_numeric_different(self):
        result = handle_numeric(10.0, 15.0, 1e-6, 1.0)
        assert result["score"] < 100.0
        assert result["distance"] > 0

    def test_numeric_zero_ref(self):
        result = handle_numeric(0.0, 5.0, 1e-6, 1.0)
        assert result["score"] == 0.0  # distance >> dmax

    def test_numeric_none(self):
        result = handle_numeric(None, 5.0, 1e-6, 1.0)
        assert result["missing"] is True

    def test_categorical_match(self):
        result = handle_categorical("격식체", "격식체")
        assert result["score"] == 100.0

    def test_categorical_mismatch(self):
        result = handle_categorical("격식체", "개조식")
        assert result["score"] == 0.0

    def test_categorical_none(self):
        result = handle_categorical(None, "격식체")
        assert result["missing"] is True

    def test_set_identical(self):
        result = handle_set(["A", "B"], ["A", "B"])
        assert result["score"] == 100.0

    def test_set_partial_overlap(self):
        result = handle_set(["A", "B", "C"], ["B", "C", "D"])
        assert 0 < result["score"] < 100

    def test_set_no_overlap(self):
        result = handle_set(["A"], ["B"])
        assert result["score"] == 0.0

    def test_set_both_empty(self):
        result = handle_set([], [])
        assert result["score"] == 100.0

    def test_distribution_identical(self):
        dist = {"격식체": 0.5, "개조식": 0.5}
        result = handle_distribution(dist, dist)
        assert result["score"] == 100.0

    def test_distribution_different(self):
        ref = {"격식체": 0.8, "개조식": 0.2}
        inp = {"격식체": 0.2, "개조식": 0.8}
        result = handle_distribution(ref, inp)
        assert result["score"] < 100.0


class TestPenalties:
    def test_tone_mismatch_penalty(self):
        ref = {"tone": {"dominant_style": "격식체"}}
        inp = {"tone": {"dominant_style": "개조식"}}
        penalties = apply_penalties(ref, inp, DEFAULT_CONFIG)
        assert any(p["rule"] == "P_TONE_MISMATCH" for p in penalties)
        assert sum(p["points"] for p in penalties) == 10

    def test_no_penalty_when_matched(self):
        ref = {"tone": {"dominant_style": "격식체"}}
        inp = {"tone": {"dominant_style": "격식체"}}
        penalties = apply_penalties(ref, inp, DEFAULT_CONFIG)
        assert not any(p["rule"] == "P_TONE_MISMATCH" for p in penalties)

    def test_date_format_mixed_penalty(self):
        ref = {"format": {"date_formats": ["YYYY-MM-DD"]}}
        inp = {"format": {"date_formats": ["YYYY-MM-DD", "YYYY.MM.DD"]}}
        penalties = apply_penalties(ref, inp, DEFAULT_CONFIG)
        assert any(p["rule"] == "P_DATE_FORMAT_MIXED" for p in penalties)


class TestSubScores:
    def test_basic(self):
        distances = {
            "structure.line_count": {"score": 80.0},
            "structure.blank_line_ratio": {"score": 90.0},
            "tone.dominant_style": {"score": 100.0},
        }
        result = compute_sub_scores(distances)
        assert result["structure"] == 85.0
        assert result["tone"] == 100.0

    def test_missing_data_skipped(self):
        distances = {
            "structure.line_count": {"missing": True},
            "tone.dominant_style": {"score": 50.0},
        }
        result = compute_sub_scores(distances)
        assert result["structure"] == 0.0
        assert result["tone"] == 50.0


class TestAggregate:
    def test_no_penalty(self):
        sub_scores = {"structure": 80, "tone": 90, "lexical": 70, "format": 60, "punctuation": 50}
        result = aggregate_score(sub_scores, [], DEFAULT_CONFIG)
        assert result["penalty_points"] == 0
        assert result["final_score"] == result["base_score"]

    def test_with_penalty(self):
        sub_scores = {"structure": 80, "tone": 90, "lexical": 70, "format": 60, "punctuation": 50}
        penalties = [{"points": 10}]
        result = aggregate_score(sub_scores, penalties, DEFAULT_CONFIG)
        assert result["penalty_points"] == 10
        assert result["final_score"] == result["base_score"] - 10

    def test_clamp_to_zero(self):
        sub_scores = {"structure": 5, "tone": 5, "lexical": 5, "format": 5, "punctuation": 5}
        penalties = [{"points": 100}]
        result = aggregate_score(sub_scores, penalties, DEFAULT_CONFIG)
        assert result["final_score"] == 0.0


# ===== score_profiles e2e =====

class TestScoreProfiles:
    def test_identical_profiles(self):
        profile = build_profile("본 보고서는 데이터 분석을 합니다. 결론은 다음과 같습니다.")
        result = score_profiles(profile, profile)
        assert result["score"] == 100.0

    def test_different_profiles(self):
        ref = build_profile("본 보고서는 데이터 분석을 합니다. AWS를 활용하였습니다. 결론은 다음과 같습니다.")
        inp = build_profile("- 대충 이거\n- 저거\n- 그거\n- ㅋㅋ 뭐 이런거")
        result = score_profiles(ref, inp)
        assert result["score"] < 80  # 스타일이 크게 다름
        assert "sub_scores" in result
        assert "penalties" in result

    def test_result_structure(self):
        ref = build_profile("격식체 문서입니다.")
        inp = build_profile("격식체 문서입니다.")
        result = score_profiles(ref, inp)
        assert "score" in result
        assert "sub_scores" in result
        assert "penalties" in result
        assert "distances" in result
        assert "meta" in result
        assert "version" in result
