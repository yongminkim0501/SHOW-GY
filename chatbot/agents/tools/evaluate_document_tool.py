"""문서 평가 도구 — 현재 본문을 팀장(승인자) 누적 프로필 기준으로 점수화.

룰베이스 evaluator 로 점수/영역별 점수를 계산하고, 그 데이터를 ToolMessage 로 돌려준다.
goto 를 지정하지 않으므로 tool_node → dispatcher_agent 기본 엣지로 복귀하고,
dispatcher LLM(예: Gemini Flash 라우팅)이 그 점수 데이터로 자연어 피드백을 작성한다.

기준 프로필은 state 가 아니라 DB 에서 조회한다(approver_id 기준 승인문서 프로필 누적 집계).
"""

import asyncio
import logging
from typing import Annotated

from langchain_core.tools import tool, InjectedToolCallId
from langchain_core.messages import ToolMessage
from langgraph.prebuilt import InjectedState
from langgraph.types import Command

from chatbot.states.state import LangGraphState
from chatbot.agents.tools.html_to_text import html_to_text
from chatbot.langchain_service.repos.db_common_repo import (
    get_approved_profiles_by_approver,
)
from evaluator.aggregation import aggregate_profiles
from evaluator.evaluate import evaluate_against_reference

logger = logging.getLogger(__name__)

_CATEGORY_LABELS = {
    "structure": "구조",
    "tone": "어조",
    "lexical": "어휘/연결어",
    "format": "형식",
    "punctuation": "문장부호",
}


@tool
async def evaluate_document_tool(
    state: Annotated[LangGraphState, InjectedState],
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command:
    """사용자가 *현재 문서를 팀장 기준으로 점수 평가*해달라고 요청한 경우 호출한다.

    호출 트리거 표현 예시:
    - "이 문서 몇 점이야?", "점수 매겨줘", "팀장 기준으로 평가해줘"
    - "팀장 스타일에 얼마나 부합해?", "품질 점수 알려줘", "기준 대비 평가"

    팀장(승인자)이 승인한 문서들의 누적 프로필을 기준으로 현재 문서의 정량 점수
    (종합 + 영역별)를 계산한다. 점수 데이터를 반환하면 이후 dispatcher 가 그 근거로
    사용자에게 평가 피드백과 개선 방향을 설명한다.
    """
    document = state.document or ""
    approver_id = (getattr(state, "approver_id", "") or "").strip()
    text = html_to_text(document)

    if not text.strip():
        return _tool_message("평가할 문서 본문이 없습니다. 먼저 문서를 열어 주세요.", tool_call_id)

    if not approver_id:
        return _tool_message(
            "[정량 평가 불가] 이 문서의 승인자(팀장) 정보가 없어 팀장 기준 점수를 낼 수 없습니다. "
            "대신 문서 자체의 구조·어조·형식에 대한 정성 평가를 제공하세요.",
            tool_call_id,
        )

    profiles = await asyncio.to_thread(get_approved_profiles_by_approver, approver_id)
    if not profiles:
        return _tool_message(
            "[정량 평가 불가] 아직 팀장이 승인한 기준 문서가 없어 기준 프로필을 만들 수 없습니다(cold-start). "
            "대신 문서 자체의 구조·어조·형식에 대한 정성 평가를 제공하세요.",
            tool_call_id,
        )

    try:
        reference = await asyncio.to_thread(aggregate_profiles, profiles)
        report = await asyncio.to_thread(evaluate_against_reference, text, reference)
    except Exception as exc:
        logger.warning("[evaluate] 평가 실패(approver_id=%s): %s", approver_id, exc, exc_info=True)
        return _tool_message(f"문서 평가 중 오류가 발생했습니다: {exc}", tool_call_id)

    summary = _format_report(report, len(profiles))
    logger.info(
        "[evaluate] approver_id=%s profiles=%s final_score=%s",
        approver_id, len(profiles), report.get("final_score"),
    )
    return _tool_message(summary, tool_call_id)


def _tool_message(content: str, tool_call_id: str) -> Command:
    return Command(
        update={
            "messages": [
                ToolMessage(content, tool_call_id=tool_call_id, name="evaluate_document_tool")
            ]
        }
    )


def _format_report(report: dict, profile_count: int) -> str:
    final_score = report.get("final_score")
    cats = report.get("category_scores") or {}

    lines = [
        f"[문서 평가 결과 — 팀장 기준 {profile_count}개 승인문서 누적 프로필 대비]",
        f"종합 점수: {_fmt(final_score)}/100",
    ]
    cat_parts = [f"{label} {_fmt(cats.get(key))}" for key, label in _CATEGORY_LABELS.items()]
    lines.append("영역별 점수: " + ", ".join(cat_parts))

    scored = {k: cats.get(k) for k in _CATEGORY_LABELS if isinstance(cats.get(k), (int, float))}
    if scored:
        weakest = min(scored, key=scored.get)
        lines.append(f"가장 낮은 영역: {_CATEGORY_LABELS[weakest]} ({_fmt(scored[weakest])})")

    hints = _direction_hints(report)
    if hints:
        lines.append("")
        lines.append("[팀장 기준 대비 — 개선 방향]")
        lines.append("⚠️ 채점은 '많을수록 좋음'이 아니라 *팀장 기준값과의 거리*다. 아래 방향대로만 조언하라. "
                     "무작정 '추가/더 넣어라'라고 하지 말 것 (줄여야 점수가 오르는 경우가 있다).")
        lines.extend(hints)

    return "\n".join(lines)


def _direction_hints(report: dict) -> list:
    """약점 영역(<90점)에 대해 현재값 vs 팀장 기준값 + 방향(늘려라/줄여라)을 산출."""
    from evaluator.config.defaults import DEFAULT_CONFIG

    inp = report.get("input_profile") or {}
    ref = report.get("reference_profile") or {}
    cats = report.get("category_scores") or {}
    ftypes = DEFAULT_CONFIG.get("feature_types", {})

    out = []
    for area, label in _CATEGORY_LABELS.items():
        sc = cats.get(area)
        if not isinstance(sc, (int, float)) or sc >= 90:
            continue
        ai = inp.get(area) or {}
        ar = ref.get(area) or {}
        parts = []
        for feat, ftype in ftypes.get(area, {}).items():
            iv, rv = ai.get(feat), ar.get(feat)
            if ftype == "numeric" and isinstance(iv, (int, float)) and isinstance(rv, (int, float)):
                gap = abs(iv - rv)
                if gap > max(0.02, 0.15 * abs(rv)) or (rv == 0 and iv > 0.001):
                    direction = "줄이세요" if iv > rv else "늘리세요"
                    parts.append(f"{feat} 현재 {round(iv, 3)} / 팀장 {round(rv, 3)} → {direction}")
            elif ftype == "categorical" and rv and iv != rv:
                parts.append(f"{feat} 현재 '{iv}' / 팀장 '{rv}' → 팀장값으로")
            elif ftype == "set":
                add = sorted(set(rv or []) - set(iv or []))
                rem = sorted(set(iv or []) - set(rv or []))
                if add:
                    parts.append(f"{feat}: 팀장이 쓰는 {add[:3]} 추가")
                if rem:
                    parts.append(f"{feat}: 팀장이 안 쓰는 {rem[:3]} 제거")
        if parts:
            out.append(f"- {label}: " + " / ".join(parts[:2]))
    return out


def _fmt(value) -> str:
    if isinstance(value, (int, float)):
        return f"{round(float(value), 1)}"
    return "N/A"
