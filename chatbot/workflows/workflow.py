import os
from langgraph.graph import StateGraph, START, END

from chatbot.nodes.node import (
    dispatcher_node, light_weight_llm_node, heavy_weight_llm_node, exception_node,
)
from chatbot.nodes.state_exchange_node import transform_to_sub, transform_from_sub, transform_main_from_negative, \
    transform_main_to_negative, transform_negative_to_edit, transform_main_from_edit
from chatbot.routes.route import decide_route, topic_selection_route, negative_selection_route, exception_route

# ENV=production일 때 RedisSaver 사용 (세션 영속성), 아니면 MemorySaver (로컬 개발)
if os.getenv("ENV", "local") == "production":
    from chatbot.workflows.redis_saver_config import checkpointer
else:
    from chatbot.workflows.local_memory_saver_config import checkpointer

from chatbot.nodes import *
from chatbot.routes.route import *
from chatbot.states.state import LangGraphState
from chatbot.states.state_exchange import call_edit_sub_graph_node, call_exception_sub_graph_node
from chatbot.workflows.sub_exception_workflow import exception_sub_graph
from chatbot.workflows.sub_main_topic_selection_workflow import sub_selection_topic_graph
from chatbot.workflows.sub_negative_selection_workflow import negative_sub_graph

graph = StateGraph(LangGraphState)

graph.add_node("filtering", f_word_filter_node)
graph.add_node("direction_check", first_query_direction_check_node)
graph.add_node("style_intent", style_intent_node)  # 팀장 스타일 적용 의도 감지 + style_directive 생성
graph.add_node("light_weight_llm", light_weight_llm_node) # 해당 노드가 Redis에 문서를 저장하는 부분을 담당하기 때문에, 첫 번째 입력임을 찾아내고 첫번째 입력일 경우 실행하도록 컨디셔널 엣지를 걸어야함

graph.add_node("dispatcher", dispatcher_node)

graph.add_node("selection_main_topic", transform_to_sub | sub_selection_topic_graph | transform_from_sub)

graph.add_node("negative_selection", transform_main_to_negative | negative_sub_graph | transform_main_from_negative)

graph.add_node("transform_to_edit", transform_negative_to_edit)
graph.add_node("edit_sub_graph", call_edit_sub_graph_node)
graph.add_node("transform_from_edit", transform_main_from_edit)

graph.add_node("exception", transform_main_to_exception|exception_sub_graph|transform_main_from_exception) # 임시 -> 여기도 서브 그래프가 들어갈 예정
graph.add_node("heavy_weight_llm", heavy_weight_llm_node)
graph.add_node("response_node", response_node)
graph.add_node("ban_check", ban_check_node)  # final_response의 ban_word 마스킹 + ban_context LLM 판정

graph.add_edge(START, "filtering")
graph.add_edge("filtering", "direction_check")
graph.add_edge("direction_check", "style_intent")
graph.add_edge("style_intent", "light_weight_llm")
graph.add_edge("light_weight_llm", "dispatcher")

graph.add_conditional_edges(
    "dispatcher",
    dispatcher_router,
    {
        "MAIN_TOPIC":"selection_main_topic",
        "NEGATIVE_SELECTION":"negative_selection",
        "EDIT_DOCUMENT":"transform_to_edit",
        "EXCEPTION":"exception",
        "RESPONSE": "response_node"

    }
)
graph.add_edge("selection_main_topic", "dispatcher")
graph.add_edge("negative_selection", "dispatcher")

graph.add_edge("transform_to_edit", "edit_sub_graph")
graph.add_edge("edit_sub_graph", "transform_from_edit")
graph.add_edge("transform_from_edit", "dispatcher")

graph.add_edge("heavy_weight_llm", "ban_check")
graph.add_edge("response_node", "ban_check")
graph.add_edge("ban_check", END)

# Exception 노드에서 조건부 엣지: RESTART→light_weight_llm, EDIT→heavy_weight_llm, GENERAL→end
graph.add_conditional_edges(
    "exception",
    exception_route,
    {
        "light_weight_llm": "light_weight_llm",
        "heavy_weight_llm": "heavy_weight_llm",
        "end": "dispatcher"
    }
)

app = graph.compile(checkpointer=checkpointer)
