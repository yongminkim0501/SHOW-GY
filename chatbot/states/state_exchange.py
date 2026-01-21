# nodes/sub_edit_node.py
from langchain_core.runnables import RunnableConfig

from chatbot.states.state import LangGraphState
from chatbot.workflows.sub_edit_workflow import edit_sub_graph  # 서브 그래프 임포트
from chatbot.workflows.sub_exception_workflow import exception_sub_graph

'''async def call_edit_sub_graph_node(state: LangGraphState, config:RunnableConfig):
    """메인 State에서 서브 그래프용 입력을 생성하고 호출하는 래퍼 노드"""
    print(f"--- [DEBUG] 래퍼 함수 내부 state.redis_original_key: '{state.redis_original_key}'")
    # 1. 명시적 매핑 (Flattening)
    sub_input = {
        "redis_original_key": state.redis_original_key,
        "negative_sentence_list": state.final_response.get("negative_sentence_list", []),
        "final_response": state.final_response
    }

    print(f"--- [DEBUG] 서브 그래프 진입 전 데이터 매핑: {sub_input}")

    # 2. 서브 그래프 실행
    # 서브 그래프가 리턴하는 결과는 메인 그래프의 State로 병합됩니다.
    return await edit_sub_graph.ainvoke(sub_input, config = config)'''

'''
async def call_edit_sub_graph_node(state: LangGraphState, config: RunnableConfig):
    sub_input = {
        "redis_original_key": state.redis_original_key,
        "negative_sentence_list": state.final_response.get("negative_sentence_list", []),
        "final_response": state.final_response
    }

    # 1. 서브 그래프 실행 결과를 변수에 담습니다.
    sub_result = await edit_sub_graph.ainvoke(sub_input, config=config)

    # 2. 메인 그래프의 State 규격(final_edit_response)에 맞춰서 리턴합니다.
    # 서브 그래프가 내뱉은 'edit_document_list'를 'final_edit_response'에 매핑합니다.
    return {
        "final_edit_response": sub_result.get("edit_document_list", [])
    }'''


# nodes/sub_edit_node.py

async def call_edit_sub_graph_node(state: LangGraphState, config: RunnableConfig):
    # 1. 서브 그래프 입력 (기존과 동일)
    sub_input = {
        "redis_original_key": state.redis_original_key,
        "negative_sentence_list": state.final_response.get("negative_sentence_list",
                                                           []) if state.final_response else [],
        "final_response": state.final_response
    }

    # 2. 서브 그래프 실행
    sub_result = await edit_sub_graph.ainvoke(sub_input, config=config)

    # 3. 데이터 추출 (방어적으로 작성)
    # sub_result가 dict라면 내부를 뒤지고, 아니면 속성값을 확인합니다.
    if isinstance(sub_result, dict):
        # 서브 그래프 내부에서 'final_edit_response'라는 이름으로 리턴했으므로 그걸 꺼냅니다.
        actual_data = sub_result.get("final_edit_response", [])
    else:
        # 혹시 모를 객체 형태 대응
        actual_data = getattr(sub_result, "final_edit_response", [])

    print(f"--- [CHECK] 서브 그래프에서 꺼낸 순수 데이터: {actual_data}")

    # 4. 메인 State 업데이트 (이름표를 정확히 하나만 붙여서 리턴)
    return {
        "final_edit_response": actual_data
    }

async def call_exception_sub_graph_node(state: LangGraphState, config: RunnableConfig):
    sub_input = {
        "f_word_check": state.f_word_check
    }
    err_msg = await exception_sub_graph.ainvoke(sub_input, config = config)

    return {
        "exception_response": f"올바르지 못한 입력이 감지되었습니다. 다시 시도해주세요 : {err_msg}"
    }