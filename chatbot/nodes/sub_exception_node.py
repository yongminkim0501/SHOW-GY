from langchain_core.runnables import RunnableConfig
from chatbot.states.state import ExceptionState

async def exception_first_node(state: ExceptionState, config: RunnableConfig):
    user_exception_query = state.exception_query
    if state.f_word_check :
        update_data = {
            "err_msg": "올바르지 못한 입력이 식별되었습니다."
        }
        return update_data
    '''
    여기 예외 처리 노드로 처리되는 경우

    1. 욕설 체크 (Query문에만 한정해서 욕설을 체크함)
        - Document의 경우 욕설과 비속어 등의 대한 체크가 함수 call 형태로 해당 노드가 아닌 부정문 선정 로직에서 이뤄져야 함     
    '''

    # 예외 처리 시 LLM 응답이 필요하다면 여기서 await 호출을 추가할 수 있습니다.
    # 예: response = await common_llm.ainvoke(user_exception_query)

    # 현재는 로직 설계 단계이므로 빈 딕셔너리 혹은 관련 상태를 반환합니다.
    return {"exception_query": user_exception_query}