from langgraph.graph import StateGraph, START, END

from chatbot.states.state import ExceptionState
from chatbot.nodes import exception_dispatcher_node, analytics_node, exception_first_response_node
from chatbot.nodes.context_analysis_node import context_analysis_node

exception_sub_graph_instance = StateGraph(ExceptionState)

exception_sub_graph_instance.add_node("context_analysis_node", context_analysis_node)
exception_sub_graph_instance.add_node("exception_filter_response_node", exception_first_response_node)
exception_sub_graph_instance.add_node("exception_query_analytics", analytics_node)

exception_sub_graph_instance.add_edge(START, "context_analysis_node")

exception_sub_graph_instance.add_conditional_edges(
    "context_analysis_node",
    exception_dispatcher_node,
    {
        "first_exception_check":"exception_filter_response_node",
    "next_check":"exception_query_analytics",
    }
)

exception_sub_graph_instance.add_edge("exception_filter_response_node", END)
exception_sub_graph_instance.add_edge("exception_query_analytics", END)

exception_sub_graph = exception_sub_graph_instance.compile()
