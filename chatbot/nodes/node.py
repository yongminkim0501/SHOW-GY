from langchain_core.runnables import RunnableConfig
from langchain_core.prompts import ChatPromptTemplate
from langchain.agents import AgentExecutor, create_openai_functions_agent
from langchain_openai import ChatOpenAI

from chatbot.prompts.prompt import decision_prompt
from chatbot.states.state import RouteDecision, LangGraphState
from chatbot.config.llm import fast_model
from schemas.schema import CheckBanListResponse
from chatbot.langchain_service.tools import first_start_call,check_ban_list

from chatbot.langchain_service.tools import using_tools
from chatbot.prompts.prompt import html_response_template

async def dispatcher_node(state:LangGraphState):
    user_action = state.action
    user_query = state.query

    prompt = decision_prompt

    chain = prompt | fast_model

    response = await chain.invoke({
        "current_action": user_action,
        "user_query": user_query
    })

    response_text = response.content if hasattr(response, 'content') else str(response)
    response_text = response_text.strip().upper()

    update_data = {
        "classification": response_text,
        "action": "",  # 기본값 초기화
        "response_type": ""  # 기본값 초기화
    }
    return update_data

async def light_weight_llm_node(state: LangGraphState, config: RunnableConfig):
    redis_client = config["configurable"].get("redis_client")
    thread_id = config["configurable"].get("thread_id", "")

    # 3. 내부 툴 호출 시 await 추가
    # doc_id는 thread_id를 사용하여 고유 키 생성
    last_hash, redis_approach_key = await first_start_call(
        doc_id=thread_id, 
        document=state.html_list, 
        redis_client=redis_client
    )
    update_data = { # Redis/State 호환성을 위해 None 대신  # 기존 필드 값 변경
        "last_hash": last_hash,
        "redis_original_key": redis_approach_key,  # 새 필드 값 추가
    }
    return update_data

async def response_node(state: LangGraphState):
    response_type = state.response_type

    prompt = ChatPromptTemplate.from_messages([
        ("system",html_response_template),
        ("human", "{input}"),
        ("placeholder","{agent_scratchpad}"),
    ])
    llm = ChatOpenAI(model_name= "gpt-4o", temperature = 0)
    agent = create_openai_functions_agent(llm, using_tools, prompt)