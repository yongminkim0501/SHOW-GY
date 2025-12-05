from typing import Literal

from langgraph.graph import StateGraph, END
from graph_state_struct import GraphState

def exception_node(state: GraphState)->GraphState:
    doc_key: str

    iteration_count: int  # 몇 바퀴 돌았나 (무한루프 방지)
    has_critical_issue: bool  # 맥락/금지어 문제 여부
    has_minor_issue: bool  # 단순 문법 문제 여부

    return GraphState(
        doc_key = doc_key,
        iteration_count = iteration_count,
        has_critical_issue = has_critical_issue,
    )

def main_brain_node(state: GraphState) -> GraphState:
    doc_key: str

    iteration_count: int  # 몇 바퀴 돌았나 (무한루프 방지)
    has_critical_issue: bool  # 맥락/금지어 문제 여부
    has_minor_issue: bool  # 단순 문법 문제 여부

    return GraphState(
        doc_key=doc_key,
        iteration_count=iteration_count,
        has_critical_issue=has_critical_issue,
    )


def fast_worker_node(state: GraphState) -> GraphState:
    doc_key: str

    iteration_count: int  # 몇 바퀴 돌았나 (무한루프 방지)
    has_critical_issue: bool  # 맥락/금지어 문제 여부
    has_minor_issue: bool  # 단순 문법 문제 여부

    return GraphState(
        doc_key=doc_key,
        iteration_count=iteration_count,
        has_critical_issue=has_critical_issue,
    )

def router_logic(state: GraphState) -> Literal["heavy", "light", "end", "exception"]:
    """
    State를 보고 다음 행선지를 결정 (다이어그램의 '의사 결정 분기')
    """
    if state["iteration_count"] > 3:
        return "end"

    if state["has_critical_issue"]:
        return "heavy"

    if state["has_minor_issue"]:
        return "light"

    return "end"

workflow = StateGraph(GraphState)

workflow.add_node("exception", exception_node)
workflow.add_node("fast_worker", fast_worker_node)
workflow.add_node("main_brain", main_brain_node)

workflow.set_entry_point("analyze")

workflow.add_conditional_edges(
    "analyze",  # analyze가 끝나면
    router_logic,  # 이 함수를 실행해서 길을 물어봐라
    {  # 반환값에 따른 매핑
        "exception": "exception_agent",
        "heavy": "main_brain",
        "light": "fast_worker",
        "end": END
    }
)

workflow.add_edge("fast_worker", "analyze")
workflow.add_edge("main_brain", "analyze")
workflow.add_edge("exception_agent", "main_brain")

app = workflow.compile()