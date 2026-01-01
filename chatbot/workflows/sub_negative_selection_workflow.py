from langgraph.graph import StateGraph, START, END

from chatbot.states.state import NegativeState

negative_sub_graph = StateGraph(NegativeState)

