"""evaluate_document_tool 테스트 — degraded 분기 + 정상 경로.

repo(DB 조회)는 monkeypatch 로 대체해 DB 없이 도구 로직만 검증한다.
"""
import importlib

import pytest
from langchain_core.messages import ToolMessage

from chatbot.states.state import LangGraphState
from evaluator.extractors.profile import build_profile

# __init__ 가 동일 이름의 tool 객체로 서브모듈을 가려서, 모듈은 importlib 로 가져온다.
mod = importlib.import_module("chatbot.agents.tools.evaluate_document_tool")
evaluate_document_tool = mod.evaluate_document_tool


async def _invoke(state: LangGraphState):
    # @tool 래퍼의 InjectedState/InjectedToolCallId 주입을 우회해 실제 로직만 검증
    return await evaluate_document_tool.coroutine(state=state, tool_call_id="call_test")


def _tool_text(command) -> str:
    msg = command.update["messages"][0]
    assert isinstance(msg, ToolMessage)
    return msg.content


class TestDegraded:
    @pytest.mark.asyncio
    async def test_no_document(self):
        cmd = await _invoke(LangGraphState(document="", approver_id="L"))
        assert "본문이 없습니다" in _tool_text(cmd)

    @pytest.mark.asyncio
    async def test_no_approver(self):
        cmd = await _invoke(LangGraphState(document="<p>내용 있음</p>", approver_id=""))
        assert "정량 평가 불가" in _tool_text(cmd)
        assert "승인자" in _tool_text(cmd)

    @pytest.mark.asyncio
    async def test_cold_start_no_profiles(self, monkeypatch):
        monkeypatch.setattr(mod, "get_approved_profiles_by_approver", lambda approver_id: [])
        cmd = await _invoke(LangGraphState(document="<p>본문</p>", approver_id="L"))
        assert "정량 평가 불가" in _tool_text(cmd)
        assert "cold-start" in _tool_text(cmd)


class TestHappyPath:
    @pytest.mark.asyncio
    async def test_returns_score_summary(self, monkeypatch):
        ref_profiles = [
            build_profile("본 보고서는 데이터 분석 결과를 정리합니다. 결론은 다음과 같습니다."),
            build_profile("본 분석은 매출 추이를 검토합니다. 시사점은 아래와 같습니다."),
        ]
        monkeypatch.setattr(mod, "get_approved_profiles_by_approver", lambda approver_id: ref_profiles)

        state = LangGraphState(
            document="<p>본 보고서는 신규 시스템 도입 효과를 분석합니다. 결론은 다음과 같습니다.</p>",
            approver_id="leaderA",
        )
        cmd = await _invoke(state)
        text = _tool_text(cmd)
        assert "문서 평가 결과" in text
        assert "종합 점수" in text
        assert "영역별 점수" in text
        # dispatcher 로 복귀해야 하므로 goto 가 지정되지 않아야 함 (기본 엣지 사용)
        assert not getattr(cmd, "goto", None)
