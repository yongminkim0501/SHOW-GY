"""
도구 결과 + dispatcher 최종 AIMessage 를 정리해 응답 페이로드 구성.

- 도구가 Command 로 response_type/final_response 를 이미 세팅했으면 그대로 사용
- 도구 호출 없이 dispatcher 가 직접 AIMessage 로 응답했으면 general_chat 으로 분류
- title 생성은 별도 단계에서 (또는 backend) — 여기선 패스
"""
from langchain_core.messages import AIMessage
from chatbot.states.state import LangGraphState


async def unified_response_node(state: LangGraphState) -> dict:
    if state.response_type:
        # 도구가 이미 세팅한 경우. 그대로 사용.
        return {
            "response_type": state.response_type,
            "final_response": state.final_response,
        }

    # 도구 호출 없이 dispatcher 가 직접 응답한 경우 → general_chat
    last_ai = None
    for m in reversed(state.messages or []):
        if isinstance(m, AIMessage):
            last_ai = m
            break

    text = ""
    if last_ai is not None:
        text = (last_ai.content or "").strip() if isinstance(last_ai.content, str) else ""

    return {
        "response_type": "general_chat",
        "final_response": text or "응답을 생성하지 못했습니다.",
    }
