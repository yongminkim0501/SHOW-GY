"""
도구 결과 + dispatcher 최종 AIMessage 를 정리해 응답 페이로드 구성.

우선순위:
1. 도구가 Command 로 response_type/final_response 를 이미 세팅했으면 그대로 사용 (사용자선택형 도구).
2. 즉시응답형 도구가 텍스트만 반환한 ToolMessage — dispatcher 가 후속 응답을 못 만든 경우에도 그 텍스트를 final_response 로 사용.
3. 도구 호출 없이 dispatcher 가 직접 AIMessage 로 응답한 경우 → general_chat.
4. 모두 실패 → 안전한 fallback 메시지.
"""
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from chatbot.states.state import LangGraphState


# ToolMessage 가 응답 텍스트로 직접 쓰일 때 사용할 response_type 매핑.
# (tool name → response_type)
_TOOL_RESPONSE_TYPE = {
    "flex_document_tool": "flex_document",
    "qa_tool": "qa",
    "summary_tool": "summary",
}


def _current_turn_messages(messages: list) -> list:
    """가장 최근 HumanMessage 부터 끝까지 = 현재 턴.

    이전 턴의 ToolMessage / AIMessage 가 새 응답 자리에 잘못 사용되는 것을 방지.
    """
    if not messages:
        return []
    last_human_idx = -1
    for i, m in enumerate(messages):
        if isinstance(m, HumanMessage):
            last_human_idx = i
    if last_human_idx == -1:
        return list(messages)
    return list(messages[last_human_idx:])


async def unified_response_node(state: LangGraphState) -> dict:
    # 1) 도구가 Command 로 이미 세팅한 경우 그대로 사용
    if state.response_type:
        return {
            "response_type": state.response_type,
            "final_response": state.final_response,
        }

    current_turn = _current_turn_messages(state.messages or [])

    # 2) 도구 호출 없이 dispatcher 가 직접 응답한 경우 (자유 대화) → general_chat
    #    이 케이스가 chat-first 통합 그래프의 *주 동선*이므로 ToolMessage 보다 먼저 본다.
    for m in reversed(current_turn):
        if isinstance(m, AIMessage):
            content = m.content
            text = content.strip() if isinstance(content, str) else ""
            tool_calls = getattr(m, "tool_calls", None) or []
            if text and not tool_calls:
                return {
                    "response_type": "general_chat",
                    "final_response": text,
                }
            break

    # 3) 현재 턴 안 ToolMessage (즉시응답형 도구 결과) — dispatcher 가 후속 응답을
    #    못 만든 케이스 대비 fallback. 이전 턴 ToolMessage 는 _current_turn_messages
    #    가 잘라줘서 들어오지 않음.
    for m in reversed(current_turn):
        if isinstance(m, ToolMessage):
            content = m.content
            text = content.strip() if isinstance(content, str) else ""
            if text:
                tool_name = getattr(m, "name", "") or ""
                response_type = _TOOL_RESPONSE_TYPE.get(tool_name, "flex_document")
                return {
                    "response_type": response_type,
                    "final_response": text,
                }
            break

    # 4) 모두 실패
    return {
        "response_type": "general_chat",
        "final_response": "응답을 생성하지 못했습니다.",
    }
