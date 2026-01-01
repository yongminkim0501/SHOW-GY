from langgraph.graph import StateGraph, START, END

from chatbot.states.state import NegativeState
from chatbot.nodes.sub_negative_selection_node import check_main_topic_node

negative_sub_graph = StateGraph(NegativeState)

negative_sub_graph.add_node("check_main_topic_node",check_main_topic_node)

negative_sub_graph.add_edge(START,"check_main_topic_node")
negative_sub_graph.add_edge("check_main_topic_node",END)

negative_sub_graph = negative_sub_graph.compile()
# 여기 워크 플로우에 지금은 main_topic과의 문장 단위 비교만 존재하지만, 실제로는 ban_list 등의 로직을 처리하기 위한 노드 필요