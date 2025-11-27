from fastapi import Depends
from redis import Redis

from service.redis.redis_service import RedisClient
from service.redis.redis_dependency import redis_client
from service.llm.langchain_client import llm
from service.llm.langchain_service import LangChainService
from repository.llm.langchain_repository import LangChainRepository

def get_llm()->llm:
    return llm

def get_llm_client(llm: llm = Depends(get_llm))->LangChainService:
    return LangChainService(llm=llm, doc_crud=None) # 문서에 대한 CRUD 만들어야

def get_redis()->redis_client:
    return redis_client

def get_redis_client(redis_client:Redis = Depends(get_redis))->RedisClient:
    return RedisClient(redis_client=redis_client)

def get_llm_repository(redis: RedisClient = Depends(get_redis_client)):
    return LangChainRepository(redis = redis)
