from langgraph.graph import StateGraph, START, END

from chatbot.nodes.node import (
    dispatcher_node, light_weight_llm_node, heavy_weight_llm_node, exception_node, selection_negative_sentence_node
)
from chatbot.nodes.state_exchange_node import transform_to_sub, transform_from_sub
from chatbot.routes.route import decide_route
from chatbot.states.state import LangGraphState
from chatbot.workflows.sub_main_topic_selection_workflow import sub_selection_topic_graph

graph = StateGraph(LangGraphState)

graph.add_node("dispatcher", dispatcher_node)
graph.add_node("light_weight_llm", light_weight_llm_node)
graph.add_node("heavy_weight_llm", heavy_weight_llm_node)
graph.add_node("exception", exception_node)

graph.add_node("selection_main_topic", transform_to_sub | sub_selection_topic_graph | transform_from_sub)
# -> sub graph 연결 방법 (transform node를 만들어서 request, response 변환 과정을 합쳐서 하나의 노드로 만들어야 함.)

graph.add_node("selection_negative_sentence", selection_negative_sentence_node)

graph.add_edge(START, "dispatcher")

graph.add_conditional_edges(
    "dispatcher",
    decide_route,
    {
        "light_weight_llm": "light_weight_llm",
        "heavy_weight_llm": "heavy_weight_llm",
        "exception": "exception"
    }
)

graph.add_edge("light_weight_llm", "selection_main_topic")

graph.add_edge("selection_main_topic", "selection_negative_sentence")

graph.add_edge("selection_negative_sentence",END)
graph.add_edge("second_llm", END)
graph.add_edge("exception", END)

app = graph.compile()