from chatbot.langchain_service.tools.common_filter_tool import f_word_filtering
from chatbot.states.state import LangGraphState

async def f_word_filter_node(state: LangGraphState):
    query = state.query
    filter_check = f_word_filtering(query = query)

    if filter_check :
        update_data = {
            "f_word_check" : True
        }
    else :
        update_data = {
            "f_word_check" : False
        }
    return update_data

async def chatbot