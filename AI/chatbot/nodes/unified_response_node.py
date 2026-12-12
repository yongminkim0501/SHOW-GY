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


import json
import re

# dispatcher 가 평가/약점 응답 시 추가하는 마커 — frontend 에 노출 전 추출 + 제거.
# greedy 매칭 (.*) — 내부 JSON 의 ] 가 sentence/reason 안에 있어도 가장 바깥 닫는 ⟦/FEEDBACK⟧ 까지 잡음.
_FEEDBACK_MARKER_RE = re.compile(r"⟦FEEDBACK⟧\s*(.*?)\s*⟦/FEEDBACK⟧", re.DOTALL)


def _extract_feedback_items(text: str) -> tuple[str, list[dict]]:
    """응답 텍스트에서 ⟦FEEDBACK⟧ ... ⟦/FEEDBACK⟧ 마커를 찾아 JSON 파싱 후 제거.
    핵심 원칙: 마커가 보이면 *무조건* 텍스트에서 제거. JSON 파싱 성공/실패는 별개 — 파싱 실패해도 마커는 빠짐.
    """
    if not text:
        return text, []
    m = _FEEDBACK_MARKER_RE.search(text)
    if not m:
        # 닫는 마커 없이 시작 마커만 있는 경우 (LLM 출력 truncated) — 시작 마커 이후 다 자름
        start_idx = text.find("⟦FEEDBACK⟧")
        if start_idx != -1:
            return text[:start_idx].rstrip(), []
        return text, []

    # 1) 텍스트에서 마커 영역 무조건 제거
    cleaned = (text[: m.start()] + text[m.end():]).rstrip()

    # 2) 그 안 내용을 JSON 으로 파싱 시도 — 성공하면 feedback_items 반환, 실패하면 빈 리스트
    inner = (m.group(1) or "").strip()
    try:
        items = json.loads(inner)
        if not isinstance(items, list):
            return cleaned, []
        items = [
            {"sentence": str(it.get("sentence", "")), "reason": str(it.get("reason", ""))}
            for it in items if isinstance(it, dict)
        ]
        items = [it for it in items if it["sentence"]]
        return cleaned, items
    except Exception:
        return cleaned, []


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
            # Anthropic streaming 시 content 가 list[dict] 형태일 수 있어 text 만 추출
            if isinstance(content, str):
                text = content.strip()
            elif isinstance(content, list):
                parts = []
                for blk in content:
                    if isinstance(blk, dict) and blk.get("type") == "text" and isinstance(blk.get("text"), str):
                        parts.append(blk["text"])
                    elif isinstance(blk, str):
                        parts.append(blk)
                text = "".join(parts).strip()
            else:
                text = ""
            tool_calls = getattr(m, "tool_calls", None) or []
            if text and not tool_calls:
                # 평가/약점 응답 시 dispatcher 가 ⟦FEEDBACK⟧ 마커를 추가했을 수 있음 — 추출 + 제거.
                cleaned_text, feedback_items = _extract_feedback_items(text)
                update = {
                    "response_type": "general_chat",
                    "final_response": cleaned_text,
                }
                if feedback_items:
                    update["feedback_items"] = feedback_items
                return update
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
