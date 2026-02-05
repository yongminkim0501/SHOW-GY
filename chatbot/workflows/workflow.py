from langgraph.graph import StateGraph, START, END
#from langgraph.checkpoint.memory import MemorySaver -> 로컬 개발
#from langgraph.checkpoint.redis import RedisSaver # 실제 배포

from chatbot.workflows.redis_saver_config import checkpointer
from chatbot.nodes.node import (
    dispatcher_node, light_weight_llm_node, heavy_weight_llm_node, exception_node,
    process_selection_node
)
from chatbot.nodes.state_exchange_node import transform_to_sub, transform_from_sub, transform_main_from_negative, \
    transform_main_to_negative, transform_negative_to_edit, transform_main_from_edit
from chatbot.routes.route import decide_route, topic_selection_route, negative_selection_route, exception_route
from chatbot.states.state import LangGraphState
from chatbot.workflows.sub_edit_workflow import edit_sub_graph
from chatbot.workflows.sub_main_topic_selection_workflow import sub_selection_topic_graph
from chatbot.workflows.sub_negative_selection_workflow import negative_sub_graph

graph = StateGraph(LangGraphState)

graph.add_node("dispatcher", dispatcher_node)
graph.add_node("light_weight_llm", light_weight_llm_node)
graph.add_node("heavy_weight_llm", heavy_weight_llm_node)
graph.add_node("exception", exception_node)

graph.add_node("selection_main_topic", transform_to_sub | sub_selection_topic_graph | transform_from_sub)
graph.add_node("process_selection_node", process_selection_node)

# -> sub graph 연결 방법 (transform node를 만들어서 request, response 변환 과정을 합쳐서 하나의 노드로 만들어야 함.)
graph.add_node("selection_negative_node", transform_main_to_negative | negative_sub_graph | transform_main_from_negative)
graph.add_node("edit_document_node", transform_negative_to_edit | edit_sub_graph | transform_main_from_edit)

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
graph.add_edge("selection_main_topic", "process_selection_node")
graph.add_edge("process_selection_node", "topic_selection_dispatcher")
graph.add_conditional_edges(
    "topic_selection_dispatcher", # interrupt 이후 여기로 이동
    topic_selection_route, # interrupt에서 결정된 사항을 확인하고
    {
        "selection_negative_node": "selection_negative_node", # 부정문 선정 로직으로 가거나
        "exception": "exception" # 일단 예외 노드로 이동
    }
)

# 이 부분에서 이렇게 연결이 아닌, selection_main_topic 노드는 END state로 마무리가 되므로 사용자 응답으로 값을 보내주는 엔드포인트로 보내야 함
# 아래쪽은 예시 코드이기 때문에 변경 예정
graph.add_edge("selection_negative_node","negative_selection_dispatcher")
graph.add_conditional_edges(
    "negative_selection_dispatcher",
    negative_selection_route,
    {
        "edit_document_node":"edit_document_node",
        "exception":"exception"
    }
)


graph.add_edge("heavy_weight_llm", END)

# Exception 노드에서 조건부 엣지 추가 (기존 END 연결 삭제)
graph.add_conditional_edges(
    "exception",
    exception_route,
    {
        "light_weight_llm": "light_weight_llm",
        "heavy_weight_llm": "heavy_weight_llm",
        "end": END
    }
)

app = graph.compile(
    checkpointer=checkpointer,
    interrupt_before=[
        "process_selection_node",
        "negative_selection_dispatcher"
    ]
)