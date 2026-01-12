from openai import OpenAI

from chatbot.langchain_service.tools.common_filter_tool import f_word_filtering
from core.config import settings
from chatbot.states.state import LangGraphState

open_ai_client = OpenAI(api_key=settings.OPEN_AI_API_KEY)

async def edit_node_by_negative_main_topic(state: LangGraphState):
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