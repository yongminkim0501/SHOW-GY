"""chatbot.agents.tools.html_to_text 테스트."""
from chatbot.agents.tools.html_to_text import html_to_text
from evaluator.extractors.profile import build_profile


class TestHtmlToText:
    def test_empty(self):
        assert html_to_text("") == ""
        assert html_to_text("   ") == ""

    def test_plain_text_passthrough(self):
        assert html_to_text("안녕하세요. 문서입니다.") == "안녕하세요. 문서입니다."

    def test_paragraph_newlines(self):
        out = html_to_text("<p>첫 문단</p><p>둘째 문단</p>")
        assert "첫 문단" in out and "둘째 문단" in out
        assert out.count("\n") >= 1

    def test_unordered_list_marker(self):
        out = html_to_text("<ul><li>사과</li><li>배</li></ul>")
        assert "- 사과" in out
        assert "- 배" in out

    def test_ordered_list_marker(self):
        out = html_to_text("<ol><li>첫째</li><li>둘째</li></ol>")
        assert "1. 첫째" in out
        assert "2. 둘째" in out

    def test_br_to_newline(self):
        out = html_to_text("줄1<br>줄2")
        assert "줄1" in out and "줄2" in out
        assert "\n" in out

    def test_tags_stripped(self):
        out = html_to_text("<p>강조 <strong>텍스트</strong> 끝</p>")
        assert "<strong>" not in out
        assert "강조" in out and "텍스트" in out


class TestIntegrationWithBuildProfile:
    def test_list_detected_after_conversion(self):
        html = "<ul><li>항목 하나</li><li>항목 둘</li><li>항목 셋</li></ul>"
        text = html_to_text(html)
        profile = build_profile(text)
        assert profile["structure"]["bullet_line_ratio"] > 0
