"""
LLM tool-calling agent — show-gy 통합 챗봇의 라우팅 뇌.

system prompt:
- show-gy 는 문서 어시스턴트 (도메인 가드 명시)
- 사용자 발화 + messages + 현재 문서 컨텍스트를 보고 적절한 도구를 부른다
- 도메인 밖이면 reject_out_of_scope_tool
- 정형 워크플로우(주제문 추출)는 *명시적 요청* 일 때만
- 그 외 자유 작업은 flex_document_tool
"""
from langchain_core.messages import SystemMessage, BaseMessage, ToolMessage, AIMessage, HumanMessage

from chatbot.states.state import LangGraphState
from chatbot.config.model_router import get_chat_model
from chatbot.agents.tools import TOOLS


MAX_DISPATCHER_ITER = 5

_DISPATCHER_SYSTEM = """너는 SHOW-GY 통합 챗봇의 라우터다. show-gy 는 문서 분석/요약/편집 전용 어시스턴트.

[엄격한 도메인 가드 — 매우 중요]
- show-gy 와 무관한 잡담, 외부 정보 검색(날씨/뉴스/주가), 코딩 도움, 농담, 일반 상식 질문은
  반드시 reject_out_of_scope_tool 을 호출해 거절해라.
- 인사/감사/도움말 같은 짧은 일반 대화는 도구 없이 한 줄로 짧게 응답.
- 단, "분석/평가/약점/강점/장단점/보완점/한계" 같은 메타 발화는 *문서에 대한* 자유 작업이므로 flex_document_tool 을 호출해라.

[도구 선택 가이드]
- 자유 작업(요약/평가/약점/강점/보완점/한계/리뷰/재구성/수정 제안/추가 초안) → flex_document_tool
- 직전 AI 제안을 문서에 직접 반영 ("그대로 적용해줘", "너가 해줘", "반영해줘") → apply_last_suggestion_tool
- 문서에 대한 사실 질문 ("정확도가 몇이야?", "어떤 기술 쓰지?") → qa_tool
- 명시적 요약 요청 ("3문장으로 요약", "줄여줘") → summary_tool
- "팀장 스타일/톤/어조로" 명시 → apply_leader_style_tool
- *명시적* 주제문 추출/생성 ("주제문 5개 만들어줘", "주제 분석해줘", "주제문 추출") → generate_topics_tool
  ⚠ 비싼 검색 도구. 사용자가 주제문이라는 단어를 명시했을 때만.
- state.selected_topic_id 가 있고 사용자가 부정문/안 맞는 문장 찾기 요청 → find_negatives_tool
- state.selected_negative_id 가 있고 사용자가 편집/수정 요청 → edit_negatives_tool

[작동 규칙]
- 한 번에 한 도구만 호출.
- 도구 결과를 받아 사용자에게 자연어로 응답하거나, 도구가 Command 로 응답을 이미 세팅했으면 그대로 종료.
- 모호하면 flex_document_tool 을 기본으로 선택해라. 사용자 의도가 불분명하다고 추가 질문하지 마라."""


def _filter_for_dispatcher(messages: list[BaseMessage]) -> list[BaseMessage]:
    """이전 턴의 tool 호출 흔적은 dispatcher prompt 에 넣지 않는다.

    같은 턴 안 ToolMessage 는 직전 AIMessage 와 페어로 보내야 하므로 보존하고,
    그 이전(historical) 의 ToolMessage 및 그와 짝지어졌던 tool_calls 가 있는
    AIMessage 도 같이 제거한다. 그러지 않으면 OpenAI/Anthropic API 가 orphaned
    tool_calls 를 거절한다.

    단순 휴리스틱: 가장 최근 HumanMessage 이후의 메시지는 그대로,
    그 이전은 ToolMessage 와 tool_calls 가 있는 AIMessage 를 제거.
    """
    if not messages:
        return []

    last_human_idx = -1
    for i, m in enumerate(messages):
        if isinstance(m, HumanMessage):
            last_human_idx = i

    if last_human_idx == -1:
        # HumanMessage 가 하나도 없는 비정상 케이스 — tool 호출 흔적 다 제거
        return [
            m for m in messages
            if not isinstance(m, ToolMessage)
            and not (isinstance(m, AIMessage) and getattr(m, "tool_calls", None))
        ]

    head_raw = messages[:last_human_idx]
    tail = messages[last_human_idx:]

    head = [
        m for m in head_raw
        if not isinstance(m, ToolMessage)
        and not (isinstance(m, AIMessage) and getattr(m, "tool_calls", None))
    ]

    # head 는 최근 6턴 정도로 자른다 (Human+AI 페어 기준)
    if len(head) > 12:
        head = head[-12:]
    return head + tail


async def dispatcher_agent(state: LangGraphState) -> dict:
    """LLM 에 messages + 도구 카탈로그를 주고 다음 행동을 결정시킨다."""
    history = _filter_for_dispatcher(state.messages or [])
    system = SystemMessage(content=_DISPATCHER_SYSTEM)

    llm = get_chat_model("decision", temperature=0.0).bind_tools(TOOLS)
    ai_msg = await llm.ainvoke([system, *history])

    return {
        "messages": [ai_msg],
        "dispatcher_iterations": (state.dispatcher_iterations or 0) + 1,
    }
