from langchain_core.runnables import RunnableConfig
from langchain_core.prompts import ChatPromptTemplate

from chatbot.config.model_router import get_chat_model

from chatbot.states.state import ExceptionState


async def exception_first_response_node(state: ExceptionState):
    if state.f_word_check:
        update_data = {
            "err_msg": "올바르지 못한 입력이 식별되었습니다."
        }
    elif not state.input_check:
        # input_check=False → 임베딩 유사도 검증 실패
        update_data = {
            "err_msg": "상황에 맞지 않는 입력 입니다. 문서 가이드를 위한 알맞은 입력을 넣어주세요!"
        }
    else:
        update_data = {
            "err_msg": state.exception_query
        }
    return update_data

async def exception_dispatcher_node(state: ExceptionState, config: RunnableConfig)->str:
    if state.f_word_check:
        return "first_exception_check"
    if not state.input_check:
        return "first_exception_check"

    return "next_check"

from langchain.tools import tool

@tool
async def make_context(query):
    """
    :param query:
    :return:
    """

@tool
async def get_qdrant_data(query):
    """
    :param query:
    :return:
    """

@tool
async def get_rdb_data(query):
    """
    :param query:
    :return:
    """

@tool
async def check_html_db():
    """
    :return:
    """
tool_list = [make_context, get_qdrant_data, get_rdb_data]

async def analytics_node(state: ExceptionState, config: RunnableConfig):
    query = state.exception_query

    response = await get_chat_model("exception").ainvoke(f"다음 질의문을 분석해주세요: {query}")
    update_data = {
        "err_msg": response.content if hasattr(response, 'content') else str(response)
    }
    return update_data
