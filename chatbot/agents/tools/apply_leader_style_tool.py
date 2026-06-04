"""팀장 스타일 적용 도구 — 정책 4종(style_profile + team_rule(=style_directive) + ban_context + ban_word_list)
통합 + 본문 전체 마크다운 재작성 → revised_document 형식으로 frontend Quill 통째 반영.

(기존 surgical 편집 버전 handle_apply_leader_style 은 라이브러리에 남아 있지만 이 도구는 사용 안 함.)
"""
import logging
from typing import Annotated

from langchain_core.tools import tool, InjectedToolCallId
from langchain_core.messages import ToolMessage, HumanMessage, AIMessage
from langgraph.prebuilt import InjectedState
from langgraph.types import Command

from chatbot.states.state import LangGraphState
from chatbot.handlers import simple_handlers

logger = logging.getLogger(__name__)


def _recent_conversation_text(messages, max_msgs: int = 8, each_cap: int = 600, total_cap: int = 2000) -> str:
    """직전 대화(평가 피드백/이전 제안/사용자 발화)를 자연어 텍스트로 정리.

    재작성 핸들러가 사용자 의도와 평가 피드백을 참조하도록 넘긴다.
    빈 tool-call AIMessage 와 SystemMessage 는 제외. ToolMessage(평가 점수 등)는 포함.
    """
    if not messages:
        return ""

    collected: list[str] = []
    for m in messages:
        if isinstance(m, HumanMessage):
            role = "사용자"
        elif isinstance(m, AIMessage):
            role = "어시스턴트"
        elif isinstance(m, ToolMessage):
            role = "도구결과"
        else:
            continue
        content = m.content if isinstance(m.content, str) else ""
        text = content.strip()
        if not text:
            continue
        if len(text) > each_cap:
            text = text[:each_cap] + " …"
        collected.append(f"{role}: {text}")

    if not collected:
        return ""
    joined = "\n".join(collected[-max_msgs:])
    if len(joined) > total_cap:
        joined = joined[-total_cap:]
    return joined


@tool
async def apply_leader_style_tool(
    state: Annotated[LangGraphState, InjectedState],
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command:
    """사용자가 *팀장 스타일/톤/규칙으로 문서를 점검하고 바꿔달라*고 명시 요청한 경우 호출한다.

    팀장이 설정한 4가지 정책을 모두 통합 적용해 본문 전체를 재작성:
    - 팀장 누적 스타일 (style_profile)
    - 팀장 명시 규칙 (team_rule → style_directive 자연어 가이드)
    - 팀장 금칙 문맥 (ban_context)
    - 금지 단어 목록 (ban_word_list)

    결과는 revised_document 로 frontend Quill 에 통째 반영된다.
    """
    query = state.query or ""
    document = state.document or ""
    backup_for_undo = getattr(state, "document_raw", "") or document
    style_profile = state.style_profile or ""
    style_directive = state.style_directive or ""
    ban_context = state.ban_context
    ban_word_list = state.ban_word_list or []
    team_rule = getattr(state, "team_rule", None) or {}
    conversation_context = _recent_conversation_text(getattr(state, "messages", None))

    result = await simple_handlers.handle_apply_leader_style_revise(
        query=query,
        document_text=document,
        style_profile=style_profile,
        style_directive=style_directive,
        ban_context=ban_context,
        ban_word_list=ban_word_list,
        team_rule=team_rule,
        conversation_context=conversation_context,
    )
    data = (result or {}).get("data") or {}
    response_type = (result or {}).get("response_type") or "apply_document"

    explain = data.get("final_response") or "팀장 정책에 맞춰 문서를 재작성했어요."
    revised = data.get("revised_document") or ""

    logger.warning(
        "[LEADER-STYLE-DEBUG] doc_len=%s style_profile_len=%s directive_len=%s team_rule=%r "
        "ban_word_count=%s ban_context=%r response_type=%s explain_len=%s revised_len=%s revised_preview=%r",
        len(document),
        len(style_profile),
        len(style_directive),
        team_rule,
        len(ban_word_list) if ban_word_list else 0,
        (str(ban_context)[:60] if ban_context else None),
        response_type,
        len(explain),
        len(revised),
        revised[:200] if revised else "<EMPTY>",
    )

    return Command(
        update={
            "messages": [
                ToolMessage(explain, tool_call_id=tool_call_id, name="apply_leader_style_tool")
            ],
            "response_type": response_type,
            "final_response": explain,
            "revised_document": revised,
            # diff_summary_tool 이 "방금 뭐 바꿨어?" 응답하려면 적용 *전* 본문이 필요.
            "previous_document": backup_for_undo,
        },
        goto="unified_response_node",
    )
