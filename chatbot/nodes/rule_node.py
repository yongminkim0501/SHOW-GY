from openai import OpenAI

from core.config import settings
from chatbot.states.state import LangGraphState

open_ai_client = OpenAI(api_key=settings.OPEN_AI_API_KEY)

async def edit_node_by_negative_main_topic(state: LangGraphState) -> bool:
    query = state.query

    response = open_ai_client.moderations.create(input = query)
    results_data = response.results
    result = results_data[0]
    flag = result.flagged

    if flag : return True
    return False # -> flag가 True 인 경우 옳지 못한 콘텐츠가 들어왔다고 판단