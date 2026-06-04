"""apply_leader_style_tool 이 직전 대화(평가 피드백/사용자 요청)를 참조하는지 검증."""
import importlib

import pytest
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage

from chatbot.states.state import LangGraphState

tool_mod = importlib.import_module("chatbot.agents.tools.apply_leader_style_tool")
_recent_conversation_text = tool_mod._recent_conversation_text


class TestRecentConversationText:
    def test_empty(self):
        assert _recent_conversation_text(None) == ""
        assert _recent_conversation_text([]) == ""

    def test_roles_labeled_and_empty_skipped(self):
        msgs = [
            HumanMessage(content="이 문서 평가해줘"),
            AIMessage(content="", tool_calls=[{"name": "evaluate_document_tool", "args": {}, "id": "c1"}]),
            ToolMessage(content="종합 점수: 36.2/100, 어조 0.0", tool_call_id="c1", name="evaluate_document_tool"),
            AIMessage(content="어조 점수가 낮습니다. 격식체로 바꾸세요."),
            HumanMessage(content="팀장 스타일로 다듬어줘"),
        ]
        out = _recent_conversation_text(msgs)
        assert "사용자: 이 문서 평가해줘" in out
        assert "도구결과: 종합 점수: 36.2/100" in out
        assert "어시스턴트: 어조 점수가 낮습니다" in out
        # 빈 tool-call AIMessage 는 제외
        assert out.count("어시스턴트:") == 1

    def test_each_cap(self):
        long = "가" * 1000
        out = _recent_conversation_text([HumanMessage(content=long)], each_cap=100)
        assert "…" in out
        assert len(out) < 200


class TestToolPassesContext:
    @pytest.mark.asyncio
    async def test_conversation_context_forwarded_to_handler(self, monkeypatch):
        captured = {}

        async def fake_revise(**kwargs):
            captured.update(kwargs)
            return {"response_type": "apply_document",
                    "data": {"final_response": "적용했어요", "revised_document": "# 재작성"}}

        monkeypatch.setattr(tool_mod.simple_handlers, "handle_apply_leader_style_revise", fake_revise)

        state = LangGraphState(
            query="팀장 스타일로 다듬어줘",
            document="<p>이번 분기 정리임 ㅋㅋ</p>",
            style_profile="격식체, 두괄식 선호",
            messages=[
                HumanMessage(content="이 문서 평가해줘"),
                ToolMessage(content="종합 점수: 36.2/100, 가장 낮은 영역: 어조 0.0",
                            tool_call_id="c1", name="evaluate_document_tool"),
                AIMessage(content="어조가 0점이라 격식체로 바꿔야 합니다."),
                HumanMessage(content="팀장 스타일로 다듬어줘"),
            ],
        )
        await tool_mod.apply_leader_style_tool.coroutine(state=state, tool_call_id="c2")

        ctx = captured.get("conversation_context", "")
        assert "어조" in ctx           # 평가 피드백이 전달됨
        assert "36.2" in ctx           # 점수 데이터가 전달됨
        assert captured.get("query") == "팀장 스타일로 다듬어줘"  # 사용자 요청도 전달
