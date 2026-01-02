from langgraph.graph import StateGraph, START, END

from chatbot.states.state import MainTopicState

edit_sub_graph_instance = StateGraph(MainTopicState)

edit_sub_graph_instance.add_node("",)

edit_sub_graph_instance.add_edge(START,)
edit_sub_graph_instance.add_edge(,END)


edit_sub_graph = edit_sub_graph_instance.compile()