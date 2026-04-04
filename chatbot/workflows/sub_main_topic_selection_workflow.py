from langgraph.graph import StateGraph, START, END

from chatbot.states.state import MainTopicState
from chatbot.routes.route import conditional_input_document_route
from chatbot.nodes import (
    generate_query_node, topic_generation_node, input_document_node,parallel_search_node,
    input_document_dispatcher_node
)
topic_sub_graph = StateGraph(MainTopicState)
# Node_1 -> 검색 쿼리문 생성
# Node_2 -> 검색 병렬 처리 및 (응답 : 네이버 검색 응답 5가지 / 구글 검색 응답 5가지)
# Node_3 -> 질의문 확인 후 내부 문서 호출 필요 시 호출 하여 내부 DB 확인 / 내부 문서 호출과 입력 문서 같이 처리 -> 필요 x
# Node_4 -> Node 2번, 3번 응답 모두 Node_4의 요청으로 들어감
# => 이를 통해 Node 4 Response (주제문 5가지 생성)
# 주제문 5가지 생성 시 -> 사용자에게 제공하여 피드백 (피드백 확정 선택 시, 해당 주제문을 통하여 부정문 선정 로직으로 넘어감)
# -> 주제문이 맘에 들지 않는 경우 피드백 쿼리문 추가하여
# Node_1 또는 Node_4 (Request에 요청 사항 query문에 추가) 등으로 넘어가 다시 response 생성 -> 다시 호출 시에 넘어갈 때 분석 로직 추가(지금은 필요 x)
# 정확히는 피드백 쿼리에 따라 node 선택하는 add_conditional_edges 추가
topic_sub_graph.add_node("generate_search_node", generate_query_node)
topic_sub_graph.add_node("parallel_search_node", parallel_search_node)
topic_sub_graph.add_node("input_document_node", input_document_node)
topic_sub_graph.add_node("5_topic_sentence_node", topic_generation_node)
topic_sub_graph.add_node("input_document_dispatcher_node", input_document_dispatcher_node)

topic_sub_graph.add_edge(START, "generate_search_node")
topic_sub_graph.add_conditional_edges(
    "input_document_dispatcher_node",
    conditional_input_document_route, # type: ignore
    {
        "input_document": "input_document_node",
        "skip_to_next": "5_topic_sentence_node"
    }
)

topic_sub_graph.add_edge("generate_search_node", "parallel_search_node")
topic_sub_graph.add_edge("parallel_search_node", "5_topic_sentence_node")
topic_sub_graph.add_edge("input_document_node", "5_topic_sentence_node")
topic_sub_graph.add_edge("5_topic_sentence_node", END)

sub_selection_topic_graph = topic_sub_graph.compile()