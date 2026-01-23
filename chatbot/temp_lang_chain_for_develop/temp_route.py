from typing import Literal

from temp_state import LangGraphState

def first_decide_route(state: LangGraphState) -> str:
    if state.input_check == True and state.f_word_check == True :
        return "light_weight_llm"
    return "exception"