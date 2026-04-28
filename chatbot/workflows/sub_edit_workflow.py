from langgraph.graph import StateGraph, START, END

from chatbot.states.state import EditState
from chatbot.nodes.sub_edit_node import edit_dispatcher_node, edit_node_by_negative_main_topic

edit_sub_graph_instance = StateGraph(EditState)

edit_sub_graph_instance.add_node("edit_dispatcher_node", edit_dispatcher_node)
edit_sub_graph_instance.add_node("edit_node",edit_node_by_negative_main_topic)

edit_sub_graph_instance.add_edge(START,"edit_dispatcher_node")
edit_sub_graph_instance.add_edge("edit_dispatcher_node","edit_node")
edit_sub_graph_instance.add_edge("edit_node", END)

edit_sub_graph = edit_sub_graph_instance.compile()
