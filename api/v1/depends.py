from fastapi import Depends
from langchain.agents import AgentExecutor
from langchain_groq import ChatGroq
from redis import Redis
from sqlalchemy.orm import Session

from service.llm.llm_service import LLMService
from service.llm.llm_dependency import FastLLMToolsDependency, MainLLMToolsDependency
#from service.llm.llm_tools import FastLLMToolsReposistory
from service.redis.redis_dependency import redis_client
from service.redis.redis_service import RedisClient
from service.llm.llm_agent import AgentConfig
from service.llm.llm_config import main_model, fast_model
from database.local_develop_session import get_db

def get_redis()->redis_client:
    return redis_client

def get_redis_client(redis_client:Redis = Depends(get_redis))->RedisClient:
    return RedisClient(redis_client=redis_client)

def get_main_model()->ChatGroq:
    return main_model

def get_fast_model()->ChatGroq:
    return fast_model

def get_LLM_tools_Dependency(fast_model: ChatGroq = Depends(get_fast_model))->FastLLMToolsDependency:
    return FastLLMToolsDependency(fast_model = fast_model)

def get_LLM_Agent_Dependency(main_model: ChatGroq = Depends(get_main_model))->MainLLMToolsDependency:
    return MainLLMToolsDependency(main_model=main_model)

def get_agent_executor(main_model: ChatGroq = Depends(get_main_model))->AgentExecutor:
    return AgentConfig(main_model = main_model).get_agent()

def get_llm_service(agent_executor:AgentExecutor = Depends(get_agent_executor)):
    return LLMService(agent_executor=agent_executor)
