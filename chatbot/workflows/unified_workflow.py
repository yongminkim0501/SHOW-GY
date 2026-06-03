"""
통합 LangGraph — show-gy 챗봇.

구조:
  START → filtering → domain_guard → style_intent
        → dispatcher_agent ⇌ tool_node
        → unified_response_node → ban_check → END
"""
from langgraph.graph import StateGraph, START, END
from langgraph.prebuilt import ToolNode

from chatbot.states.state import LangGraphState
from chatbot.workflows.redis_saver_config import checkpointer

# 정책 노드들 (기존 코드 재사용)
from chatbot.nodes.rule_node import (
    f_word_filter_node,
    style_intent_node,
    ban_check_node,
)
from chatbot.nodes.domain_guard_node import domain_guard_node
from chatbot.nodes.unified_response_node import unified_response_node
from chatbot.nodes.plan_node import plan_node

# Agent + 도구
from chatbot.agents.dispatcher_agent import dispatcher_agent, MAX_DISPATCHER_ITER
from chatbot.agents.tools import TOOLS


# 도메인 가드 라우터 — domain_in_scope=False 면 reject 응답으로 바로 점프
def _after_domain_guard(state: LangGraphState) -> str:
    if not state.domain_in_scope:
        # filtering 단계에서 욕설/금칙어 차단된 케이스도 여기로 옴
        return "unified_response_node_reject"
    return "style_intent"


def _domain_reject_node(state: LangGraphState) -> dict:
    return {
        "response_type": "exception",
        "final_response": (
            "죄송합니다. SHOW-GY는 문서 분석/요약/편집 전용 어시스턴트입니다. "
            "문서 작업과 관련된 요청을 해 주세요."
        ),
    }


# dispatcher → tool_node or unified_response_node 분기
def _after_dispatcher(state: LangGraphState) -> str:
    if (state.dispatcher_iterations or 0) >= MAX_DISPATCHER_ITER:
        return "unified_response_node"
    last = state.messages[-1] if state.messages else None
    tool_calls = getattr(last, "tool_calls", None) if last else None
    if tool_calls:
        return "tool_node"
    return "unified_response_node"


graph = StateGraph(LangGraphState)

graph.add_node("filtering", f_word_filter_node)
graph.add_node("domain_guard", domain_guard_node)
graph.add_node("style_intent", style_intent_node)
graph.add_node("plan", plan_node)
graph.add_node("dispatcher_agent", dispatcher_agent)
graph.add_node("tool_node", ToolNode(TOOLS))
graph.add_node("unified_response_node", unified_response_node)
graph.add_node("unified_response_node_reject", _domain_reject_node)
graph.add_node("ban_check", ban_check_node)

graph.add_edge(START, "filtering")
graph.add_edge("filtering", "domain_guard")
graph.add_conditional_edges(
    "domain_guard",
    _after_domain_guard,
    {
        "style_intent": "style_intent",
        "unified_response_node_reject": "unified_response_node_reject",
    },
)
graph.add_edge("style_intent", "plan")
graph.add_edge("plan", "dispatcher_agent")
graph.add_conditional_edges(
    "dispatcher_agent",
    _after_dispatcher,
    {
        "tool_node": "tool_node",
        "unified_response_node": "unified_response_node",
    },
)
# tool_node 가 Command(goto=...) 를 반환하면 그곳으로, 아니면 dispatcher 로 복귀
graph.add_edge("tool_node", "dispatcher_agent")
graph.add_edge("unified_response_node", "ban_check")
graph.add_edge("unified_response_node_reject", "ban_check")
graph.add_edge("ban_check", END)

app = graph.compile(checkpointer=checkpointer)
