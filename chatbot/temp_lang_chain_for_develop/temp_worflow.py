from langgraph.graph import StateGraph, START, END

from chatbot.temp_lang_chain_for_develop.temp_route import *
from chatbot.temp_lang_chain_for_develop.temp_state import *
from chatbot.nodes import *

graph = StateGraph(LangGraphState)

graph.add_node("filtering", f_word_filter_node)
graph.add_node("direction_check_node", first_query_direction_check_node)
graph.add_node("selection_main_topic", transform_to_sub | sub_selection_topic_graph | transform_from_sub)


graph.add_node("exception_workflow", exception_node) # Exception Sub Workflow로 구성할 예정


graph.add_edge(START, "filtering")
graph.add_edge("filtering", "direction_check_node")
graph.add_conditional_edges(
    "direction_check_node",
    first_decide_route,
    {
        "light_weight_llm": "light_weight_llm",
        "exception": "exception"
    }
)
graph.add_node("light_weight_llm", "selection_main_topic")