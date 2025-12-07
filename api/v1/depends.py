from fastapi import Depends
from redis import Redis

from service.redis.redis_service import RedisClient
from chatbot.workflows.workflow import compile_agent_graph
from chatbot.service import LLM_service

def get_compiled_graph()->compile_agent_graph:
    return compile_agent_graph()

def get_llm_service(graph:compile_agent_graph = Depends(get_compiled_graph))->LLM_service:
    return LLM_service(graph = graph)



