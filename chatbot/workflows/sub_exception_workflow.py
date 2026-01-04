from langgraph.graph import StateGraph, START, END

from chatbot.states.state import ExceptionState
from chatbot.nodes.sub_exception_node import exception_first_node

edit_sub_graph_instance = StateGraph(ExceptionState)

edit_sub_graph_instance.add_node("exception_first_node",exception_first_node)

edit_sub_graph_instance.add_edge(START,"exception_first_node")
edit_sub_graph_instance.add_edge("exception_first_node", END)

edit_sub_graph = edit_sub_graph_instance.compile()