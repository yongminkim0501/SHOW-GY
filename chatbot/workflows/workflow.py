from langgraph.graph import StateGraph, START, END

#from chatbot.workflows.redis_saver_config import checkpointer
from chatbot.workflows.local_memory_saver_config import checkpointer
from chatbot.nodes import *
from chatbot.routes.route import decide_route, topic_selection_route, negative_selection_route
from chatbot.states.state import LangGraphState
from chatbot.states.state_exchange import call_edit_sub_graph_node, call_exception_sub_graph_node
from chatbot.workflows.sub_edit_workflow import edit_sub_graph # -> workflow은 같은 디렉토리 내부여서 따로 init 설정 x
from chatbot.workflows.sub_main_topic_selection_workflow import sub_selection_topic_graph
from chatbot.workflows.sub_negative_selection_workflow import negative_sub_graph

graph = StateGraph(LangGraphState)

graph.add_node("filtering", f_word_filter_node)

graph.add_node("dispatcher", dispatcher_node)
graph.add_node("light_weight_llm", light_weight_llm_node)
graph.add_node("heavy_weight_llm", heavy_weight_llm_node)

graph.add_node("transform_to_exception",transform_main_to_exception)
graph.add_node("exception_sub_graph", call_exception_sub_graph_node)
graph.add_node("transform_from_exception",transform_main_from_exception)

graph.add_node("selection_main_topic", transform_to_sub | sub_selection_topic_graph | transform_from_sub)

# -> sub graph 연결 방법 (transform node를 만들어서 request, response 변환 과정을 합쳐서 하나의 노드로 만들어야 함.)
graph.add_node("selection_negative_node", transform_main_to_negative | negative_sub_graph | transform_main_from_negative)
#graph.add_node("edit_document_node", transform_negative_to_edit | edit_sub_graph | transform_main_from_edit)
# -> 이 파트 오류로 인하여 확인 및 안정서을 위하여 분리

graph.add_node("transform_to_edit", transform_negative_to_edit)
graph.add_node("edit_sub_graph", call_edit_sub_graph_node)
graph.add_node("transform_from_edit", transform_main_from_edit)


graph.add_edge(START, "filtering")
graph.add_edge("filtering","dispatcher")

graph.add_conditional_edges(
    "dispatcher",
    decide_route,
    {
        "light_weight_llm": "light_weight_llm",
        "heavy_weight_llm": "light_weight_llm",
        "exception": "exception"
    }
)

graph.add_edge("light_weight_llm", "selection_main_topic")
graph.add_conditional_edges(
    "selection_main_topic",
    topic_selection_route, # interrupt에서 결정된 사항을 확인하고
    {
        "selection_negative_node": "selection_negative_node", # 부정문 선정 로직으로 가거나
        "exception": "exception" # 일단 예외 노드로 이동
    }
)
# 이 부분에서 이렇게 연결이 아닌, selection_main_topic 노드는 END state로 마무리가 되므로 사용자 응답으로 값을 보내주는 엔드포인트로 보내야 함
# 아래쪽은 예시 코드이기 때문에 변경 예정
'''graph.add_conditional_edges(
    "selection_negative_node",
    negative_selection_route,
    {
        "edit_document_node":"edit_document_node",
        "exception":"exception"
    }
)''' # -> 노드 분리로 인하여 변경
graph.add_conditional_edges(
    "selection_negative_node",
    negative_selection_route,
    {
        "edit_document_node":"transform_to_edit",
        "exception":"exception"
    }
)
graph.add_edge("transform_to_edit", "edit_sub_graph")
graph.add_edge("edit_sub_graph", "transform_from_edit")

graph.add_edge("transform_to_exception","exception_sub_graph")
graph.add_edge("exception_sub_graph", "transform_from_exception")

graph.add_edge("transform_from_exception", END)
graph.add_edge("transform_from_edit", END)
graph.add_edge("heavy_weight_llm", END)
graph.add_edge("exception", END)

app = graph.compile(
    checkpointer=checkpointer,
    interrupt_before = [
        "selection_negative_node",
        "transform_to_edit"
    ]
)