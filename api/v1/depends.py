from fastapi import Depends
from redis import Redis
from sqlalchemy.orm import Session

from service.redis.redis_service import RedisClient
from service.doc.doc_service import DocService
from repository.doc.doc_repository import DocRepository
from service.redis.redis_dependency import redis_client
from service.llm.langchain_client import llm
from service.llm.langchain_service import LangChainService
from repository.llm.langchain_repository import LangChainRepository
from database.local_develop_session import get_db

def get_document_crud(db: Session = Depends(get_db))->DocRepository:
    return DocRepository(db=db)

def get_document_service(doc_repository: DocRepository = Depends(get_document_crud))->DocService:
    return DocService(doc_repository=doc_repository)

def get_llm()->llm:
    return llm

def get_llm_client(llm: llm = Depends(get_llm), doc_crud: DocRepository = Depends(get_document_crud))->LangChainService:
    return LangChainService(llm=llm, doc_crud=doc_crud)

def get_redis()->redis_client:
    return redis_client

def get_redis_client(redis_client:Redis = Depends(get_redis))->RedisClient:
    return RedisClient(redis_client=redis_client)

def get_llm_repository(redis: RedisClient = Depends(get_redis_client)):
    return LangChainRepository(redis = redis)
