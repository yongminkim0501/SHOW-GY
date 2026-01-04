from langgraph.graph import StateGraph, START, END

from chatbot.states.state import ExceptionState
from chatbot.nodes import exception_first_node

exception_sub_graph_instance = StateGraph(ExceptionState)

exception_sub_graph_instance.add_node("exception_first_node",exception_first_node)

exception_sub_graph_instance.add_edge(START,"exception_first_node")
exception_sub_graph_instance.add_edge("exception_first_node", END)

exception_sub_graph = exception_sub_graph_instance.compile()