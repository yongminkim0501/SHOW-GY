from langchain_core.runnables import RunnableConfig
from chatbot.states.state import ExceptionState

async def exception_first_node(state: ExceptionState, config: RunnableConfig):
    user_exception_query = state.exception_query
    if state.f_word_check :
        update_data = {
            "err_msg": "올바르지 못한 입력이 식별되었습니다."
        }
        return update_data
    else:
        if state.input_check:
            update_data = {
                "err_msg": "상황에 맞지 않는 입력 입니다. 문서 가이드를 위한 알맞은 입력을 넣어주세요!"
            }
        else:
            update_data = {
                "err_msg": user_exception_query
            }
    return update_data
