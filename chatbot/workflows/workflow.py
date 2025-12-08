from langgraph.graph import StateGraph, START, END

from chatbot.nodes.node import (
    dispatcher_node, first_llm_node, second_llm_node, exception_node, topic_extract_node
)
from chatbot.routes.route import decide_route
from chatbot.states.state import LangGraph_State

graph = StateGraph(LangGraph_State)

graph.add_node("dispatcher", dispatcher_node)
graph.add_node("first_llm", first_llm_node)
graph.add_node("second_llm", second_llm_node)
graph.add_node("exception", exception_node)

graph.add_node("selection_main_topic", topic_extract_node)
graph.add_node("check_ban_list", lambda s: print("금칙어 확인"))
graph.add_node("selection_negative_sentence", lambda s: print("부정 문장 선정"))

graph.add_edge(START, "dispatcher")

graph.add_conditional_edges(
    "dispatcher",
    decide_route,
    {
        "first_llm": "first_llm",
        "second_llm": "second_llm",
        "exception": "exception"
    }
)

graph.add_edge("first_llm", "selection_main_topic")

graph.add_edge("selection_main_topic", "selection_negative_sentence")

graph.add_edge("selection_negative_sentence", END)
graph.add_edge("second_llm", END)
graph.add_edge("exception", END)

app = graph.compile()