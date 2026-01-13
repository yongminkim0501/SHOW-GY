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

    1. 매 경우의 예상치 못한 처리 -> 입력 같은 경우 
    -> 첫 입력에 대한 예외 처리의 경우 -> 유사도 검색 등을 이용하여 전혀 말이 안되는 수준의 입력이 들어올 경우 예외 처리를 통하여 빠르게 처리 시킴
    2. 이외의 처리
        - 첫 dispatcher 노드
        -> 분석, 수정, 변경, 고쳐줘 등의 요청이 아닌 경우 일단 전부 exception 노드로 보냄
            -> 근데 지금 dispatcher 노드에서 평가 분석 요약 수정 등이 first에 박혀있는데 바로 second로 가는 경우 second는 수정 분석 등의 요구
            -> 이 경우 뭐를 기준으로 뭐를 수정해야할까? 저 수정 요청도 결국은 주제문에 꽂혀야 하지 않나
        -> 요약 : 첫 dispatcher 노드의 exception의 경우, 우리 핵심 로직에 맞지 않으면 전부 exception에 박힘

    해당 노드에서 연결되는 AI의 경우 보편적이고 특이하지 않은 많은 query를 처리할 수 있는 모델로 설계되어야 함     
    '''

    # 예외 처리 시 LLM 응답이 필요하다면 여기서 await 호출을 추가할 수 있습니다.
    # 예: response = await common_llm.ainvoke(user_exception_query)

    # 현재는 로직 설계 단계이므로 빈 딕셔너리 혹은 관련 상태를 반환합니다.
    return {"exception_query": user_exception_query}