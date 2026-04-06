import os

from langchain_core.runnables import RunnableConfig
from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import OpenAIEmbeddings

from chatbot.config.model_router import get_chat_model
from core.config import settings

os.environ["OPENAI_API_KEY"] = settings.OPEN_AI_API_KEY

# LangChain 1.2.0 호환성을 위한 조건부 import
try:
    from langchain.agents.openai_functions_agent.base import create_openai_functions_agent
    from langchain.agents.agent import AgentExecutor
    AGENT_AVAILABLE = True
except ImportError:
    try:
        from langchain.agents import create_openai_functions_agent, AgentExecutor
        AGENT_AVAILABLE = True
    except ImportError:
        AGENT_AVAILABLE = False

from chatbot.states.state import ExceptionState


async def exception_first_response_node(state: ExceptionState):
    if state.f_word_check:
        update_data = {
            "err_msg": "올바르지 못한 입력이 식별되었습니다."
        }
    else:
        if state.input_check:
            update_data = {
                "err_msg": "상황에 맞지 않는 입력 입니다. 문서 가이드를 위한 알맞은 입력을 넣어주세요!"
            }
        else:
            update_data = {
                "err_msg": state.exception_query
            }
    return update_data

async def exception_dispatcher_node(state: ExceptionState, config: RunnableConfig)->str:
    if state.f_word_check :
        return "first_exception_check"
    if state.input_check:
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
    
    if AGENT_AVAILABLE:
        try:
            template = """
                당신은 질의문을 분석하고 우리 서비스 전체를 관리 감독하는 감독자입니다.
                -> 여기서 쓰일 파트는 질의문을 분석해서 context를 생성하여 우리 챗봇에 원래 기능에 박히게 해야함
            """

            prompt = ChatPromptTemplate.from_messages([
                ("system", template),
                ("human","{input}"),
                ("placeholder","{agent_scratchpad}"),
            ])

            llm = get_chat_model("exception")
            agent = create_openai_functions_agent(llm, tool_list, prompt)
            executor = AgentExecutor(agent=agent, tools = tool_list, verbose = True)
            
            # AgentExecutor 실행
            result = await executor.ainvoke({"input": query})
            
            update_data = {
                "err_msg": result.get("output", "분석이 완료되었습니다.")
            }
            return update_data
        except Exception as e:
            # Agent 실행 실패 시 간단한 LLM 호출로 대체
            print(f"Agent 실행 실패, LLM으로 대체: {e}")
            llm = get_chat_model("exception")
            response = await llm.ainvoke(f"다음 질의문을 분석해주세요: {query}")
            update_data = {
                "err_msg": response.content if hasattr(response, 'content') else str(response)
            }
            return update_data
    else:
        # Agent를 사용할 수 없는 경우 간단한 LLM 호출로 대체
        llm = get_chat_model("exception")
        response = await llm.ainvoke(f"다음 질의문을 분석해주세요: {query}")
        update_data = {
            "err_msg": response.content if hasattr(response, 'content') else str(response)
        }
        return update_data
